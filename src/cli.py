"""Local CLI for Milestone 1 PDF manifest preparation, finalization, and validation."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from src.eval_deterministic import evaluate_deterministic
from src.eval_import import import_evaluation_result
from src.eval_prep import DEFAULT_EVAL_ROOT, prepare_evaluation_package
from src.ingestion import prepare_run
from src.validation import strict_load_json, validate_file


def _cmd_prepare(args: argparse.Namespace) -> int:
    run_dir, manifest = prepare_run(
        Path(args.pdf),
        args.property_id,
        output_root=Path(args.output_root),
    )
    print(json.dumps({"run_dir": str(run_dir), "manifest_path": str(run_dir / "manifest.json"), **manifest}, indent=2))
    return 0


def _cmd_finalize(args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest)
    trusted_manifest = strict_load_json(manifest_path)
    classification = trusted_manifest.get("document_classification", {})
    if isinstance(classification, dict) and classification.get("status") == "ignored":
        print(
            "Refusing to finalize extraction for an ignored document "
            f"({classification.get('candidate_document_type')}); metadata-only retention applies.",
            file=sys.stderr,
        )
        return 2

    draft = strict_load_json(Path(args.draft))
    if not isinstance(draft, dict):
        print("Draft JSON must be an object.", file=sys.stderr)
        return 2

    # Attach trusted file_manifest deterministically; do not trust model-generated manifest fields.
    draft["file_manifest"] = trusted_manifest["file_manifest"]

    out_path = Path(args.out) if args.out else manifest_path.parent / "extraction.json"
    out_path.write_text(json.dumps(draft, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    sidecar_path = Path(args.sidecar) if args.sidecar else out_path.parent / "validation_sidecar.json"
    source_pdf = Path(trusted_manifest["source_path"]) if "source_path" in trusted_manifest else None
    result, _ = validate_file(
        out_path,
        manifest_path=manifest_path,
        source_pdf_path=source_pdf if (source_pdf and source_pdf.is_file()) else None,
        sidecar_out=sidecar_path,
    )
    _print_validation_summary(out_path, sidecar_path, result)
    return 0 if result.structural_status == "passed" else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    json_path = Path(args.json)
    manifest_path = Path(args.manifest) if args.manifest else None
    pdf_path = Path(args.pdf) if args.pdf else None
    sidecar_path = Path(args.sidecar) if args.sidecar else None

    result, _ = validate_file(
        json_path,
        manifest_path=manifest_path,
        source_pdf_path=pdf_path,
        sidecar_out=sidecar_path,
    )
    _print_validation_summary(json_path, sidecar_path, result)
    return 0 if result.structural_status == "passed" else 1


def _print_validation_summary(json_path: Path, sidecar_path: Path | None, result: object) -> None:
    payload = {
        "json_path": str(json_path),
        "sidecar_path": str(sidecar_path) if sidecar_path else None,
        "structural_status": result.structural_status,
        "coverage_status": result.coverage_status,
        "schema_validator": result.schema_validator,
        "error_count": len(result.errors),
        "warning_count": len(result.warnings),
        "errors": result.errors,
        "warnings": result.warnings,
    }
    print(json.dumps(payload, indent=2))


def _cmd_eval_prepare(args: argparse.Namespace) -> int:
    eval_dir, meta = prepare_evaluation_package(
        extraction_path=Path(args.extraction),
        manifest_path=Path(args.manifest),
        output_root=Path(args.output_root),
        gold_reference_path=Path(args.gold) if args.gold else None,
        source_pdf_path=Path(args.pdf) if args.pdf else None,
        benchmark_split=args.split,
    )
    print(json.dumps({"eval_dir": str(eval_dir), **meta}, indent=2))
    return 0


def _cmd_eval_deterministic(args: argparse.Namespace) -> int:
    result, out_path = evaluate_deterministic(Path(args.eval_dir))
    print(json.dumps({"out_path": str(out_path), **result}, indent=2))
    return 0 if result["deterministic_checks"]["structural_status"] == "passed" else 1


def _cmd_eval_import(args: argparse.Namespace) -> int:
    out_path, result = import_evaluation_result(
        eval_dir=Path(args.eval_dir),
        result_path=Path(args.result),
    )
    print(
        json.dumps(
            {
                "imported_to": str(out_path),
                "verification_tier": result["verification_tier"],
                "overall_verdict": result["overall_verdict"],
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Milestone 1 disclosure ingestion and validation CLI.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_prep = subparsers.add_parser("prepare", help="Create trusted manifest and check local cache for one PDF.")
    p_prep.add_argument("--pdf", required=True, help="Explicit path to one local PDF file.")
    p_prep.add_argument("--property-id", required=True, help="Owner-supplied local property identifier.")
    p_prep.add_argument("--output-root", default="data/extracted", help="Base output directory (default: data/extracted).")
    p_prep.set_defaults(func=_cmd_prepare)

    p_fin = subparsers.add_parser("finalize", help="Attach trusted manifest to draft JSON, write extraction.json, and validate.")
    p_fin.add_argument("--draft", required=True, help="Path to model-generated draft JSON.")
    p_fin.add_argument("--manifest", required=True, help="Path to trusted manifest.json from prepare.")
    p_fin.add_argument("--out", default=None, help="Output path for finalized JSON (default: <manifest_dir>/extraction.json).")
    p_fin.add_argument("--sidecar", default=None, help="Output path for validation_sidecar.json.")
    p_fin.set_defaults(func=_cmd_finalize)

    p_val = subparsers.add_parser("validate", help="Validate an extraction JSON without calling any model.")
    p_val.add_argument("--json", required=True, help="Path to extraction JSON.")
    p_val.add_argument("--manifest", default=None, help="Optional path to trusted manifest.json.")
    p_val.add_argument("--pdf", default=None, help="Optional path to source PDF to re-verify SHA-256 bytes.")
    p_val.add_argument("--sidecar", default=None, help="Optional path to write validation_sidecar.json.")
    p_val.set_defaults(func=_cmd_validate)

    p_ep = subparsers.add_parser("eval-prepare", help="Prepare a Milestone 1 evaluation package.")
    p_ep.add_argument("--extraction", required=True, help="Path to finalized extraction.json.")
    p_ep.add_argument("--manifest", required=True, help="Path to trusted manifest.json.")
    p_ep.add_argument("--output-root", default=str(DEFAULT_EVAL_ROOT), help="Evaluation output root.")
    p_ep.add_argument("--gold", default=None, help="Optional path to human-verified gold_reference.json.")
    p_ep.add_argument("--pdf", default=None, help="Optional path to authorized source PDF.")
    p_ep.add_argument("--split", default="dev", choices=["dev", "held_out", "pilot"], help="Benchmark split.")
    p_ep.set_defaults(func=_cmd_eval_prepare)

    p_ed = subparsers.add_parser("eval-deterministic", help="Run deterministic M1 evaluation on an eval package.")
    p_ed.add_argument("--eval-dir", required=True, help="Path to evaluation package directory.")
    p_ed.set_defaults(func=_cmd_eval_deterministic)

    p_ei = subparsers.add_parser("eval-import", help="Validate and import external judge or human evaluation JSON.")
    p_ei.add_argument("--eval-dir", required=True, help="Path to evaluation package directory.")
    p_ei.add_argument("--result", required=True, help="Path to evaluation JSON file to import.")
    p_ei.set_defaults(func=_cmd_eval_import)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
