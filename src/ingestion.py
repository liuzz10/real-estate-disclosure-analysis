"""Deterministic PDF ingestion, trusted manifest generation, and local cache lookup."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src import DEFAULT_SKILL_VERSION, ONTOLOGY_VERSION, SCHEMA_VERSION
from src.document_scope import DEFAULT_SCOPE_CONFIG_PATH, classify_document

PDF_DATE_RE = re.compile(
    r"D:(\d{4})(\d{2})?(\d{2})?(\d{2})?(\d{2})?(\d{2})?"
    r"(?:([Z+\-])(\d{2})'?(\d{2})?'?)?"
)


def compute_sha256(path: Path) -> str:
    """Compute lowercase hex SHA-256 of the raw file bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_pdf_date(raw: Any) -> str | None:
    """Parse a PDF date string (e.g. D:20261101120000Z) into ISO-8601 or None."""
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    match = PDF_DATE_RE.match(text)
    if not match:
        return None
    year = int(match.group(1))
    month = int(match.group(2) or 1)
    day = int(match.group(3) or 1)
    hour = int(match.group(4) or 0)
    minute = int(match.group(5) or 0)
    second = int(match.group(6) or 0)
    try:
        dt = datetime(year, month, day, hour, minute, second)
    except ValueError:
        return None
    tz_sign = match.group(7)
    if tz_sign == "Z":
        return dt.replace(tzinfo=timezone.utc).isoformat()
    if tz_sign in ("+", "-") and match.group(8):
        tz_h = match.group(8)
        tz_m = match.group(9) or "00"
        return f"{dt.isoformat()}{tz_sign}{tz_h}:{tz_m}"
    return dt.isoformat()


def _extract_pdf_metadata_stdlib(raw_bytes: bytes) -> tuple[int, str | None, str | None]:
    """Minimal pure-stdlib PDF page count and Info date fallback when pypdf is absent."""
    if not raw_bytes.startswith(b"%PDF-"):
        raise ValueError("Input file does not start with %PDF- header")

    text = raw_bytes.decode("latin-1", errors="ignore")

    # Prefer /Type /Pages ... /Count N
    pages_counts = [
        int(m.group(1))
        for m in re.finditer(r"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", text, re.DOTALL)
    ]
    if pages_counts:
        page_count = max(pages_counts)
    else:
        # Fallback: count /Type /Page (excluding /Pages)
        single_pages = re.findall(r"/Type\s*/Page(?!s)\b", text)
        page_count = len(single_pages)

    if page_count < 1:
        raise ValueError("Could not determine valid page count (>= 1) from PDF")

    created_match = re.search(r"/CreationDate\s*\(([^)]+)\)", text)
    mod_match = re.search(r"/ModDate\s*\(([^)]+)\)", text)
    created_at = parse_pdf_date(created_match.group(1)) if created_match else None
    modified_at = parse_pdf_date(mod_match.group(1)) if mod_match else None
    return page_count, created_at, modified_at


def extract_pdf_metadata(pdf_path: Path) -> tuple[int, str | None, str | None, str]:
    """Extract (page_count, pdf_created_at, pdf_modified_at, extractor_name)."""
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(pdf_path))
        page_count = len(reader.pages)
        if page_count < 1:
            raise ValueError("PDF has 0 pages")
        info = reader.metadata or {}
        created_at = parse_pdf_date(info.get("/CreationDate"))
        modified_at = parse_pdf_date(info.get("/ModDate"))
        return page_count, created_at, modified_at, "pypdf"
    except ImportError:
        raw_bytes = pdf_path.read_bytes()
        page_count, created_at, modified_at = _extract_pdf_metadata_stdlib(raw_bytes)
        return page_count, created_at, modified_at, "stdlib_fallback"


def extract_pdf_info_metadata(pdf_path: Path) -> dict[str, str | None]:
    """Extract safe PDF Info text metadata (/Title, /Subject, /Author, /Creator) without reading page text."""
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(pdf_path))
        info = reader.metadata or {}

        def _clean(key: str) -> str | None:
            val = info.get(key)
            if val is None:
                return None
            text = str(val).strip()
            return text or None

        return {
            "title": _clean("/Title"),
            "subject": _clean("/Subject"),
            "author": _clean("/Author"),
            "creator": _clean("/Creator"),
        }
    except ImportError:
        return {"title": None, "subject": None, "author": None, "creator": None}


def sanitize_property_id(property_id: str) -> str:
    """Create a filesystem-safe directory segment from property_id."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", property_id.strip())
    cleaned = cleaned.strip("._")
    if not cleaned:
        raise ValueError("property_id must contain at least one alphanumeric character")
    return cleaned


def build_file_manifest(pdf_path: Path, property_id: str) -> tuple[dict[str, Any], str]:
    """Build the trusted file_manifest dict and return (manifest, extractor_name)."""
    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")
    if not property_id or not property_id.strip():
        raise ValueError("property_id must be a non-empty string")

    file_size = pdf_path.stat().st_size
    if file_size < 1:
        raise ValueError(f"PDF file is empty: {pdf_path}")

    sha256 = compute_sha256(pdf_path)
    page_count, created_at, modified_at, extractor = extract_pdf_metadata(pdf_path)

    manifest: dict[str, Any] = {
        "sha256": sha256,
        "file_name": pdf_path.name,
        "file_size_bytes": file_size,
        "page_count": page_count,
        "property_id": property_id.strip(),
        "pdf_created_at": created_at,
        "pdf_modified_at": modified_at,
    }
    return manifest, extractor


@dataclass(frozen=True)
class CacheLookupResult:
    status: str  # exact_cache_hit | metadata_candidate | stale_or_incomplete_match | no_match
    reason: str
    matched_run_dir: str | None
    candidates: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "matched_run_dir": self.matched_run_dir,
            "candidates": self.candidates,
        }


def _read_json_if_valid(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def lookup_local_cache(
    output_root: Path,
    file_manifest: dict[str, Any],
    *,
    schema_version: str = SCHEMA_VERSION,
    ontology_version: str = ONTOLOGY_VERSION,
    skill_version: str = DEFAULT_SKILL_VERSION,
) -> CacheLookupResult:
    """Look up exact SHA-256 cache hits scoped strictly to property_id."""
    safe_prop = sanitize_property_id(file_manifest["property_id"])
    prop_dir = output_root / safe_prop
    if not prop_dir.is_dir():
        return CacheLookupResult(
            status="no_match",
            reason="No prior runs for this property_id.",
            matched_run_dir=None,
            candidates=[],
        )

    target_sha = file_manifest["sha256"]
    target_name = file_manifest["file_name"]
    target_pages = file_manifest["page_count"]

    sha_matches_incomplete: list[dict[str, Any]] = []
    metadata_candidates: list[dict[str, Any]] = []

    for run_dir in sorted(prop_dir.glob("run-*"), reverse=True):
        if not run_dir.is_dir():
            continue
        manifest_doc = _read_json_if_valid(run_dir / "manifest.json")
        if not manifest_doc:
            continue
        prior_fm = manifest_doc.get("file_manifest")
        if not isinstance(prior_fm, dict):
            continue
        if prior_fm.get("property_id") != file_manifest["property_id"]:
            continue

        prior_sha = prior_fm.get("sha256")
        if prior_sha == target_sha:
            sidecar = _read_json_if_valid(run_dir / "validation_sidecar.json")
            extracted = _read_json_if_valid(run_dir / "extraction.json")
            versions = manifest_doc.get("versions", {})

            version_ok = (
                versions.get("schema_version") == schema_version
                and versions.get("ontology_version") == ontology_version
                and versions.get("skill_version") == skill_version
            )
            structural_ok = (
                isinstance(sidecar, dict)
                and sidecar.get("structural_status") == "passed"
                and sidecar.get("coverage_status") == "complete"
                and sidecar.get("input_json_sha256") is not None
                and extracted is not None
            )

            if version_ok and structural_ok:
                reason = (
                    "Exact SHA-256 match with compatible versions, passed structural validation, "
                    "and complete coverage."
                )
                if prior_fm.get("file_name") != target_name:
                    reason += f" (Note: prior file_name was {prior_fm.get('file_name')!r}.)"
                return CacheLookupResult(
                    status="exact_cache_hit",
                    reason=reason,
                    matched_run_dir=str(run_dir),
                    candidates=[],
                )

            reasons: list[str] = []
            if not version_ok:
                reasons.append("version_mismatch")
            if not isinstance(sidecar, dict):
                reasons.append("missing_validation_sidecar")
            else:
                if sidecar.get("structural_status") != "passed":
                    reasons.append(f"structural_status={sidecar.get('structural_status')}")
                if sidecar.get("coverage_status") != "complete":
                    reasons.append(f"coverage_status={sidecar.get('coverage_status')}")
            if extracted is None:
                reasons.append("missing_extraction_json")
            sha_matches_incomplete.append(
                {
                    "run_dir": str(run_dir),
                    "sha256": prior_sha,
                    "file_name": prior_fm.get("file_name"),
                    "reasons": reasons,
                }
            )
        elif prior_fm.get("file_name") == target_name or prior_fm.get("page_count") == target_pages:
            metadata_candidates.append(
                {
                    "run_dir": str(run_dir),
                    "sha256": prior_sha,
                    "file_name": prior_fm.get("file_name"),
                    "page_count": prior_fm.get("page_count"),
                    "reason": "metadata_only_match_different_sha256",
                }
            )

    if sha_matches_incomplete:
        return CacheLookupResult(
            status="stale_or_incomplete_match",
            reason="Found prior run(s) with same SHA-256, but not eligible for reuse.",
            matched_run_dir=None,
            candidates=sha_matches_incomplete,
        )

    if metadata_candidates:
        return CacheLookupResult(
            status="metadata_candidate",
            reason="Metadata-only candidate(s) found with different SHA-256; fresh extraction required.",
            matched_run_dir=None,
            candidates=metadata_candidates,
        )

    return CacheLookupResult(
        status="no_match",
        reason="No matching prior runs found.",
        matched_run_dir=None,
        candidates=[],
    )


def prepare_run(
    pdf_path: Path,
    property_id: str,
    *,
    output_root: Path = Path("data/extracted"),
    skill_version: str = DEFAULT_SKILL_VERSION,
    scope_config_path: Path = DEFAULT_SCOPE_CONFIG_PATH,
) -> tuple[Path, dict[str, Any]]:
    """Create a new run directory with trusted manifest.json, Stage 0 classification, and cache lookup."""
    resolved_pdf = pdf_path.expanduser().resolve()
    file_manifest, extractor = build_file_manifest(resolved_pdf, property_id)
    info_metadata = extract_pdf_info_metadata(resolved_pdf)
    classification = classify_document(
        file_name=file_manifest["file_name"],
        pdf_metadata=info_metadata,
        config_path=scope_config_path,
    )

    if classification.status == "ignored":
        cache_dict: dict[str, Any] = {
            "status": "skipped_ignored",
            "reason": classification.reason,
            "matched_run_dir": None,
            "candidates": [],
        }
    else:
        cache_result = lookup_local_cache(
            output_root,
            file_manifest,
            schema_version=SCHEMA_VERSION,
            ontology_version=ONTOLOGY_VERSION,
            skill_version=skill_version,
        )
        cache_dict = cache_result.to_dict()

    safe_prop = sanitize_property_id(property_id)
    prop_dir = output_root / safe_prop
    prop_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    short_hash = file_manifest["sha256"][:8]
    base_name = f"run-{timestamp}-{short_hash}"
    run_dir = prop_dir / base_name
    suffix = 1
    while run_dir.exists():
        suffix += 1
        run_dir = prop_dir / f"{base_name}-{suffix}"
    run_dir.mkdir(parents=True, exist_ok=False)

    manifest_payload: dict[str, Any] = {
        "prepared_at": datetime.now(timezone.utc).isoformat(),
        "source_path": str(resolved_pdf),
        "metadata_extractor": extractor,
        "versions": {
            "schema_version": SCHEMA_VERSION,
            "ontology_version": ONTOLOGY_VERSION,
            "skill_version": skill_version,
        },
        "file_manifest": file_manifest,
        "pdf_info_metadata": info_metadata,
        "document_classification": classification.to_dict(),
        "cache_lookup": cache_dict,
    }

    manifest_path = run_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return run_dir, manifest_payload
