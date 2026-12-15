"""Import and validate external LLM-as-a-Judge or human-verified evaluation results."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Sequence

from src.eval_prep import DEFAULT_EVAL_SCHEMA_PATH
from src.validation import strict_load_json, validate_json_schema

ZERO_DENOMINATOR_METRIC_PAIRS = (
    ("audited_extracted_evidence", "evidence_precision"),
    ("audited_extracted_evidence", "source_attribution_accuracy"),
    ("reference_evidence", "evidence_recall"),
    ("extracted_p0_attributes", "p0_feature_precision"),
    ("reference_p0_attributes", "p0_feature_recall"),
    ("reference_p1_facts", "p1_material_fact_coverage"),
    ("extracted_attributes_total", "normalization_accuracy"),
)


def validate_evaluation_result(
    result: Any,
    *,
    eval_package: dict[str, Any],
    eval_schema_path: Path = DEFAULT_EVAL_SCHEMA_PATH,
) -> list[str]:
    """Validate an imported LLM judge or human-verified evaluation result against schema & invariants."""
    errors, _validator = validate_json_schema(result, eval_schema_path)
    if not isinstance(result, dict):
        return errors or ["Evaluation result must be a JSON object."]

    # 1. Source identity & version compatibility
    if result.get("source_sha256") != eval_package.get("source_sha256"):
        errors.append(
            f"source_sha256 mismatch: {result.get('source_sha256')!r} != {eval_package.get('source_sha256')!r}"
        )

    pkg_versions = eval_package.get("versions", {})
    for field in ("rubric_version", "schema_version", "ontology_version", "skill_version"):
        if result.get(field) != pkg_versions.get(field):
            errors.append(f"{field} mismatch: {result.get(field)!r} != {pkg_versions.get(field)!r}")

    # 2. Zero-denominator rule: metric MUST be null when denominator is 0
    denoms = result.get("denominators", {})
    metrics = result.get("metrics", {})
    if isinstance(denoms, dict) and isinstance(metrics, dict):
        for denom_key, metric_key in ZERO_DENOMINATOR_METRIC_PAIRS:
            if denoms.get(denom_key) == 0 and metrics.get(metric_key) is not None:
                errors.append(
                    f"Zero-denominator violation: {denom_key}==0 requires {metric_key} to be null, "
                    f"got {metrics.get(metric_key)!r}"
                )

    # 3. Critical factual errors / unsupported claims must never be concealed by pass verdict
    err_counts = result.get("error_counts", {})
    verdict = result.get("overall_verdict")
    if isinstance(err_counts, dict):
        crit = int(err_counts.get("critical_factual_errors") or 0)
        unsup = int(err_counts.get("unsupported_claims") or 0)
        if (crit > 0 or unsup > 0) and verdict in {"pass", "conditional_pass"}:
            errors.append(
                f"Critical/unsupported error violation: critical_factual_errors={crit}, "
                f"unsupported_claims={unsup} cannot receive overall_verdict={verdict!r}"
            )

    # 4. Deterministic structural failure cannot be overridden to pass
    det = result.get("deterministic_checks", {})
    if isinstance(det, dict) and det.get("structural_status") == "failed" and verdict == "pass":
        errors.append("structural_status='failed' cannot receive overall_verdict='pass'")

    return errors


def _safe_slug(value: str | None, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", (value or "").strip()).strip("._")
    return cleaned or fallback


def import_evaluation_result(
    *,
    eval_dir: Path,
    result_path: Path,
    eval_schema_path: Path = DEFAULT_EVAL_SCHEMA_PATH,
) -> tuple[Path, dict[str, Any]]:
    """Validate and import an external judge or human evaluation JSON into eval_dir without overwriting."""
    pkg = strict_load_json(eval_dir / "eval_package.json")
    result = strict_load_json(result_path)
    errors = validate_evaluation_result(result, eval_package=pkg, eval_schema_path=eval_schema_path)
    if errors:
        raise ValueError("Evaluation result rejected:\n- " + "\n- ".join(errors))

    tier = result["verification_tier"]
    evaluator = result["evaluator"]
    if tier == "llm_judge":
        provider = _safe_slug(evaluator.get("provider"), "external")
        model = _safe_slug(evaluator.get("model"), "model")
        base = f"judge_{provider}_{model}"
    elif tier == "human_verified":
        reviewer = _safe_slug(evaluator.get("reviewer_id"), "human")
        base = f"human_{reviewer}"
    else:
        base = "deterministic_imported"

    out_path = eval_dir / f"{base}.json"
    suffix = 1
    while out_path.exists():
        suffix += 1
        out_path = eval_dir / f"{base}_{suffix}.json"

    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out_path, result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate and import external LLM judge or human evaluation JSON.")
    parser.add_argument("--eval-dir", required=True, help="Path to evaluation package directory.")
    parser.add_argument("--result", required=True, help="Path to evaluation JSON file to import.")
    args = parser.parse_args(argv)

    out_path, result = import_evaluation_result(eval_dir=Path(args.eval_dir), result_path=Path(args.result))
    print(json.dumps({"imported_to": str(out_path), "verification_tier": result["verification_tier"], "overall_verdict": result["overall_verdict"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
