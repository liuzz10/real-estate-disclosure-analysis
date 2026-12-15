"""Stage 0 deterministic document classification and filtering."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_SCOPE_CONFIG_PATH = ROOT_DIR / "config" / "document_scope.yaml"

DEFAULT_PROCESSING_POLICY = {
    "core": "extract",
    "supplemental": "metadata_only",
    "ignored": "skip",
    "unknown": "needs_review",
}


def normalize_text(text: str) -> str:
    """Normalize text for deterministic matching: lowercase, '_'/'-' -> space, collapse whitespace."""
    lowered = text.lower().replace("_", " ").replace("-", " ")
    return re.sub(r"\s+", " ", lowered).strip()


def normalize_filename(file_name: str) -> str:
    """Normalize a filename stem before regex matching."""
    return normalize_text(Path(file_name).stem)


@dataclass(frozen=True)
class DocumentClassification:
    status: str  # supported | ignored | needs_review
    candidate_document_type: str | None
    priority: str  # core | supplemental | ignored | unknown
    processing_action: str  # extract | metadata_only | skip | needs_review
    extraction_eligible: bool
    matched_rules: list[str]
    matched_on: list[str]  # filename | pdf_metadata
    reason: str
    ambiguity_reason: str | None
    scope_version: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "candidate_document_type": self.candidate_document_type,
            "priority": self.priority,
            "processing_action": self.processing_action,
            "extraction_eligible": self.extraction_eligible,
            "matched_rules": list(self.matched_rules),
            "matched_on": list(self.matched_on),
            "reason": self.reason,
            "ambiguity_reason": self.ambiguity_reason,
            "scope_version": self.scope_version,
        }


def load_scope_config(config_path: Path = DEFAULT_SCOPE_CONFIG_PATH) -> dict[str, Any]:
    """Load config/document_scope.yaml."""
    import yaml  # type: ignore

    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid document scope config: {config_path}")
    return data


def _match_patterns(
    patterns: list[str],
    normalized_filename: str,
    normalized_metadata: str,
) -> tuple[list[str], set[str]]:
    matched_pats: list[str] = []
    matched_sources: set[str] = set()
    for pat in patterns:
        regex = re.compile(pat, re.IGNORECASE)
        hit_fn = bool(normalized_filename and regex.search(normalized_filename))
        hit_meta = bool(normalized_metadata and regex.search(normalized_metadata))
        if hit_fn:
            matched_sources.add("filename")
        if hit_meta:
            matched_sources.add("pdf_metadata")
        if hit_fn or hit_meta:
            matched_pats.append(pat)
    return matched_pats, matched_sources


def _apply_specificity_overrides(
    supported_hits: dict[str, dict[str, Any]],
    overrides: dict[str, list[str]],
) -> dict[str, dict[str, Any]]:
    """Drop general types when a configured more-specific type also matched."""
    remaining = dict(supported_hits)
    for general_type, specific_types in overrides.items():
        if general_type not in remaining:
            continue
        matched_specifics = [t for t in specific_types if t in remaining]
        if matched_specifics:
            general_info = remaining.pop(general_type)
            for spec_type in matched_specifics:
                remaining[spec_type]["sources"] |= general_info["sources"]
    return remaining


def classify_document(
    *,
    file_name: str,
    pdf_metadata: dict[str, str | None] | None = None,
    config_path: Path = DEFAULT_SCOPE_CONFIG_PATH,
) -> DocumentClassification:
    """Classify a single PDF deterministically using normalized filename and PDF metadata."""
    config = load_scope_config(config_path)
    scope_version = str(config.get("version") or "0.2-draft")
    policy = {**DEFAULT_PROCESSING_POLICY, **(config.get("processing_policy") or {})}
    overrides = config.get("specificity_overrides") or {}

    norm_filename = normalize_filename(file_name)
    meta_parts = [
        normalize_text(str(v))
        for v in (pdf_metadata or {}).values()
        if isinstance(v, str) and v.strip()
    ]
    norm_metadata = " | ".join(p for p in meta_parts if p)

    supported_cfg = config.get("supported_types", {})
    ignored_cfg = config.get("ignored_types", {})

    supported_hits: dict[str, dict[str, Any]] = {}
    for doc_type, spec in supported_cfg.items():
        pats = spec.get("patterns", [])
        hits, sources = _match_patterns(pats, norm_filename, norm_metadata)
        if hits:
            supported_hits[doc_type] = {
                "priority": spec.get("priority", "supplemental"),
                "hits": hits,
                "sources": sources,
            }

    ignored_hits: dict[str, dict[str, Any]] = {}
    for doc_type, spec in ignored_cfg.items():
        pats = spec.get("patterns", [])
        hits, sources = _match_patterns(pats, norm_filename, norm_metadata)
        if hits:
            ignored_hits[doc_type] = {
                "hits": hits,
                "sources": sources,
            }

    # Apply configured specificity overrides (e.g., hoa_budget -> hoa, wdo_repair_authorization -> pest_wdo)
    supported_hits = _apply_specificity_overrides(supported_hits, overrides)

    all_matched_rules = [
        f"supported:{t}:{p}" for t, info in supported_hits.items() for p in info["hits"]
    ] + [
        f"ignored:{t}:{p}" for t, info in ignored_hits.items() for p in info["hits"]
    ]
    all_sources = sorted(
        {s for info in supported_hits.values() for s in info["sources"]}
        | {s for info in ignored_hits.values() for s in info["sources"]}
    )

    # 1. Ambiguous: matched both supported and ignored rules
    if supported_hits and ignored_hits:
        amb = (
            f"Matched both supported ({sorted(supported_hits)}) "
            f"and ignored ({sorted(ignored_hits)}) rules."
        )
        return DocumentClassification(
            status="needs_review",
            candidate_document_type=None,
            priority="unknown",
            processing_action=policy["unknown"],
            extraction_eligible=False,
            matched_rules=all_matched_rules,
            matched_on=all_sources,
            reason=f"Ambiguous classification: {amb}",
            ambiguity_reason=amb,
            scope_version=scope_version,
        )

    # 2. Ambiguous / mixed: matched multiple distinct supported types after specificity overrides
    if len(supported_hits) > 1:
        amb = f"Matched multiple distinct supported types ({sorted(supported_hits)}); possible compound PDF."
        return DocumentClassification(
            status="needs_review",
            candidate_document_type=None,
            priority="unknown",
            processing_action=policy["unknown"],
            extraction_eligible=False,
            matched_rules=all_matched_rules,
            matched_on=all_sources,
            reason=amb,
            ambiguity_reason=amb,
            scope_version=scope_version,
        )

    # 3. Reliable single supported match (not overridden by generic container words like "package")
    if len(supported_hits) == 1:
        doc_type, info = next(iter(supported_hits.items()))
        priority = str(info["priority"])
        action = str(policy.get(priority, "metadata_only"))
        return DocumentClassification(
            status="supported",
            candidate_document_type=doc_type,
            priority=priority,
            processing_action=action,
            extraction_eligible=(action == "extract"),
            matched_rules=all_matched_rules,
            matched_on=all_sources,
            reason=f"Matched supported document type '{doc_type}' ({priority} -> {action}).",
            ambiguity_reason=None,
            scope_version=scope_version,
        )

    # 4. Ignored match (and 0 supported matches)
    if ignored_hits:
        if len(ignored_hits) > 1:
            amb = f"Matched multiple ignored types ({sorted(ignored_hits)})."
            return DocumentClassification(
                status="ignored",
                candidate_document_type=sorted(ignored_hits)[0],
                priority="ignored",
                processing_action=policy["ignored"],
                extraction_eligible=False,
                matched_rules=all_matched_rules,
                matched_on=all_sources,
                reason=f"Matched ignored document types; skip extraction. ({amb})",
                ambiguity_reason=None,
                scope_version=scope_version,
            )
        doc_type = sorted(ignored_hits)[0]
        return DocumentClassification(
            status="ignored",
            candidate_document_type=doc_type,
            priority="ignored",
            processing_action=policy["ignored"],
            extraction_eligible=False,
            matched_rules=all_matched_rules,
            matched_on=all_sources,
            reason=f"Matched ignored document type '{doc_type}' (ignored -> {policy['ignored']}).",
            ambiguity_reason=None,
            scope_version=scope_version,
        )

    # 5. Bundle / multi-document patterns when no single specific type matched
    bundle_patterns = config.get("bundle_review_patterns", [])
    if isinstance(bundle_patterns, list):
        rev_hits, rev_sources = _match_patterns(bundle_patterns, norm_filename, norm_metadata)
        if rev_hits:
            amb = "Matched bundle/multi-document pattern with no single specific document type."
            return DocumentClassification(
                status="needs_review",
                candidate_document_type=None,
                priority="unknown",
                processing_action=policy["unknown"],
                extraction_eligible=False,
                matched_rules=[f"needs_review:{p}" for p in rev_hits],
                matched_on=sorted(rev_sources),
                reason=amb,
                ambiguity_reason=amb,
                scope_version=scope_version,
            )

    # 6. Unmatched -> unknown / needs_review (never silently ignore)
    amb = "No deterministic scope rule matched normalized filename or PDF metadata."
    return DocumentClassification(
        status="needs_review",
        candidate_document_type=None,
        priority="unknown",
        processing_action=policy["unknown"],
        extraction_eligible=False,
        matched_rules=[],
        matched_on=[],
        reason=amb,
        ambiguity_reason=amb,
        scope_version=scope_version,
    )
