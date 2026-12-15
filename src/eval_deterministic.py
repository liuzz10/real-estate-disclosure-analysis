"""Deterministic Milestone 1 evaluation scorer reusing src.validation."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from src.eval_prep import DEFAULT_EVAL_SCHEMA_PATH, DEFAULT_RUBRIC_PATH
from src.validation import (
    DEFAULT_ONTOLOGY_PATH,
    DEFAULT_SCHEMA_PATH,
    load_ontology,
    strict_load_json,
    validate_extraction,
    validate_json_schema,
)

EVALUATION_VERSION = "0.1-draft"


def evaluate_deterministic(
    eval_dir: Path,
    *,
    schema_path: Path = DEFAULT_SCHEMA_PATH,
    eval_schema_path: Path = DEFAULT_EVAL_SCHEMA_PATH,
) -> tuple[dict[str, Any], Path]:
    """Run deterministic M1 checks on an evaluation package and emit deterministic_evaluation.json."""
    pkg = strict_load_json(eval_dir / "eval_package.json")
    manifest = strict_load_json(eval_dir / "manifest.json")
    extraction = strict_load_json(eval_dir / "extraction.json")

    local_ont = eval_dir / "attribute_ontology.yaml"
    ont_path = local_ont if local_ont.is_file() else DEFAULT_ONTOLOGY_PATH
    ontology = load_ontology(ont_path)
    ont_attrs = ontology.get("attributes", {}) if isinstance(ontology.get("attributes"), dict) else {}

    pdf_name = pkg.get("authorized_pdf_bundled")
    source_pdf = (eval_dir / pdf_name) if isinstance(pdf_name, str) and pdf_name else None

    val_res = validate_extraction(
        extraction,
        trusted_manifest=manifest,
        source_pdf_path=source_pdf,
        schema_path=schema_path,
        ontology_path=ont_path,
    )

    ev_records = extraction.get("evidence_records", []) if isinstance(extraction.get("evidence_records"), list) else []
    norm_attrs = extraction.get("normalized_attributes", []) if isinstance(extraction.get("normalized_attributes"), list) else []
    ext_meta = extraction.get("extraction_metadata", {}) if isinstance(extraction.get("extraction_metadata"), dict) else {}
    file_manifest = extraction.get("file_manifest", {}) if isinstance(extraction.get("file_manifest"), dict) else {}

    p0_count = sum(
        1
        for a in norm_attrs
        if isinstance(a, dict) and ont_attrs.get(a.get("attribute_key"), {}).get("priority") == "P0"
    )
    pages_reviewed = len(ext_meta.get("pages_reviewed", [])) if isinstance(ext_meta.get("pages_reviewed"), list) else 0
    pages_total = int(file_manifest.get("page_count") or 1)

    findings = [
        {
            "code": "E_NORMALIZATION_ERROR" if "attribute" in err or "AT-" in err else "E_WRONG_CITATION" if "page" in err or "file_name" in err else "E_HALLUCINATION",
            "severity": "major",
            "record_id": None,
            "page": None,
            "summary": err,
        }
        for err in val_res.errors
    ]

    overall_verdict = "fail" if val_res.structural_status == "failed" else "needs_human_review"

    result: dict[str, Any] = {
        "evaluation_version": EVALUATION_VERSION,
        "rubric_version": str(pkg["versions"]["rubric_version"]),
        "schema_version": str(pkg["versions"]["schema_version"]),
        "ontology_version": str(pkg["versions"]["ontology_version"]),
        "skill_version": str(pkg["versions"]["skill_version"]),
        "document_id_local": str(pkg["document_id_local"]),
        "source_sha256": str(pkg["source_sha256"]),
        "evaluation_mode": str(pkg["evaluation_mode"]),
        "verification_tier": "deterministic",
        "evaluator": {
            "provider": "local_python",
            "model": None,
            "extractor_model": None,
            "reviewer_id": "deterministic_validator",
        },
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "deterministic_checks": {
            "structural_status": val_res.structural_status,
            "coverage_status": val_res.coverage_status,
            "error_count": len(val_res.errors),
            "warning_count": len(val_res.warnings),
        },
        "denominators": {
            "audited_extracted_evidence": len(ev_records),
            "reference_evidence": 0,
            "extracted_p0_attributes": p0_count,
            "reference_p0_attributes": 0,
            "reference_p1_facts": 0,
            "extracted_attributes_total": len(norm_attrs),
            "pages_total": max(1, pages_total),
            "pages_reviewed": pages_reviewed,
        },
        "metrics": {
            "evidence_precision": None,
            "evidence_recall": None,
            "source_attribution_accuracy": None,
            "p0_feature_precision": None,
            "p0_feature_recall": None,
            "p1_material_fact_coverage": None,
            "normalization_accuracy": None,
            "latency_seconds": None,
            "input_tokens": None,
            "output_tokens": None,
            "cost_usd": None,
            "cost_per_correct_p0_usd": None,
        },
        "rubric_scores": {
            "evidence_grounding_and_fidelity": None,
            "p0_feature_completeness": None,
            "normalization_accuracy": None,
            "p1_material_risk_preservation": None,
            "token_efficiency_and_noise_filtering": None,
        },
        "error_counts": {
            "critical_factual_errors": 0,
            "unsupported_claims": 0,
            "major_errors": len(val_res.errors),
            "minor_errors": 0,
            "ontology_gaps": 0,
            "source_unreadable_flags": len(ext_meta.get("unreadable_pages", [])) if isinstance(ext_meta.get("unreadable_pages"), list) else 0,
            "evaluation_uncertainties": 0,
        },
        "findings": findings,
        "overall_verdict": overall_verdict,
    }

    schema_errs, _ = validate_json_schema(result, eval_schema_path)
    if schema_errs:
        raise ValueError(f"Internal error: deterministic result failed schema: {schema_errs}")

    out_path = eval_dir / "deterministic_evaluation.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result, out_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run deterministic Milestone 1 evaluation on an eval package.")
    parser.add_argument("--eval-dir", required=True, help="Path to evaluation package directory.")
    args = parser.parse_args(argv)

    result, out_path = evaluate_deterministic(Path(args.eval_dir))
    print(json.dumps({"out_path": str(out_path), **result}, indent=2))
    return 0 if result["deterministic_checks"]["structural_status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
