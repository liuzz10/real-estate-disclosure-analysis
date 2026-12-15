"""Prepare a self-contained Milestone 1 evaluation package under data/evaluation/."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

import yaml

from src.ingestion import compute_sha256, sanitize_property_id
from src.validation import DEFAULT_ONTOLOGY_PATH, strict_load_json

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RUBRIC_PATH = ROOT_DIR / "evaluation" / "extraction" / "rubric.yaml"
DEFAULT_JUDGE_PROMPT_PATH = ROOT_DIR / "evaluation" / "extraction" / "judge_prompt.md"
DEFAULT_EVAL_SCHEMA_PATH = ROOT_DIR / "evaluation" / "extraction" / "evaluation_result.schema.json"
DEFAULT_EVAL_ROOT = Path("data/evaluation")


def prepare_evaluation_package(
    *,
    extraction_path: Path,
    manifest_path: Path,
    output_root: Path = DEFAULT_EVAL_ROOT,
    gold_reference_path: Path | None = None,
    source_pdf_path: Path | None = None,
    benchmark_split: str = "dev",
    ontology_path: Path = DEFAULT_ONTOLOGY_PATH,
    rubric_path: Path = DEFAULT_RUBRIC_PATH,
    judge_prompt_path: Path = DEFAULT_JUDGE_PROMPT_PATH,
    eval_schema_path: Path = DEFAULT_EVAL_SCHEMA_PATH,
) -> tuple[Path, dict[str, Any]]:
    """Bundle extraction, manifest, ontology, rubric, prompt, and optional gold/PDF for evaluation."""
    if benchmark_split not in {"dev", "held_out", "pilot"}:
        raise ValueError(f"Invalid benchmark_split {benchmark_split!r}; expected 'dev', 'held_out', or 'pilot'")

    manifest = strict_load_json(manifest_path)
    extraction = strict_load_json(extraction_path)
    if not isinstance(manifest, dict) or not isinstance(extraction, dict):
        raise ValueError("manifest.json and extraction.json must be JSON objects")

    fm = manifest.get("file_manifest")
    if not isinstance(fm, dict):
        raise ValueError("manifest.json missing file_manifest")

    source_sha = str(fm.get("sha256") or "")
    property_id = str(fm.get("property_id") or "")
    if not source_sha or not property_id:
        raise ValueError("file_manifest must include sha256 and property_id")

    # Verify extraction file_manifest matches trusted manifest SHA-256
    ext_fm = extraction.get("file_manifest", {})
    if ext_fm.get("sha256") != source_sha:
        raise ValueError(
            f"Extraction file_manifest.sha256 ({ext_fm.get('sha256')!r}) != "
            f"trusted manifest sha256 ({source_sha!r})"
        )

    # Verify authorized source PDF bytes if provided
    resolved_pdf: Path | None = None
    if source_pdf_path is not None:
        resolved_pdf = source_pdf_path.expanduser().resolve()
        if not resolved_pdf.is_file():
            raise FileNotFoundError(f"Authorized source PDF not found: {resolved_pdf}")
        actual_sha = compute_sha256(resolved_pdf)
        if actual_sha != source_sha:
            raise ValueError(
                f"Authorized source PDF SHA-256 mismatch: actual {actual_sha} != manifest {source_sha}"
            )

    ontology = yaml.safe_load(ontology_path.read_text(encoding="utf-8"))
    rubric = yaml.safe_load(rubric_path.read_text(encoding="utf-8"))
    ont_version = str(ontology.get("version") or "")
    rubric_version = str(rubric.get("rubric_version") or "")

    versions = manifest.get("versions", {})
    schema_version = str(extraction.get("schema_version") or versions.get("schema_version") or "")
    skill_version = str(
        extraction.get("extraction_metadata", {}).get("skill_version")
        or versions.get("skill_version")
        or ""
    )

    if extraction.get("ontology_version") != ont_version:
        raise ValueError(
            f"Extraction ontology_version ({extraction.get('ontology_version')!r}) != "
            f"current ontology version ({ont_version!r})"
        )

    safe_prop = sanitize_property_id(property_id)
    prop_dir = output_root / benchmark_split / safe_prop
    prop_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    eval_id = f"eval-{timestamp}-{source_sha[:8]}"
    eval_dir = prop_dir / eval_id
    suffix = 1
    while eval_dir.exists():
        suffix += 1
        eval_dir = prop_dir / f"{eval_id}-{suffix}"
    eval_dir.mkdir(parents=True, exist_ok=False)

    shutil.copy2(extraction_path, eval_dir / "extraction.json")
    shutil.copy2(manifest_path, eval_dir / "manifest.json")
    shutil.copy2(ontology_path, eval_dir / "attribute_ontology.yaml")
    shutil.copy2(rubric_path, eval_dir / "rubric.yaml")
    shutil.copy2(judge_prompt_path, eval_dir / "judge_prompt.md")
    shutil.copy2(eval_schema_path, eval_dir / "evaluation_result.schema.json")

    eval_mode = "reference_free"
    gold_included = False
    if gold_reference_path is not None:
        gold = strict_load_json(gold_reference_path)
        if not isinstance(gold, dict):
            raise ValueError("gold_reference.json must be a JSON object")
        shutil.copy2(gold_reference_path, eval_dir / "gold_reference.json")
        eval_mode = "reference_based"
        gold_included = True

    pdf_copied_name: str | None = None
    if resolved_pdf is not None:
        shutil.copy2(resolved_pdf, eval_dir / resolved_pdf.name)
        pdf_copied_name = resolved_pdf.name

    pkg_meta: dict[str, Any] = {
        "eval_id": eval_dir.name,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "benchmark_split": benchmark_split,
        "evaluation_mode": eval_mode,
        "property_id": property_id,
        "document_id_local": str(extraction.get("document_metadata", {}).get("document_id") or "DOC-001"),
        "source_sha256": source_sha,
        "source_file_name": fm.get("file_name"),
        "authorized_pdf_bundled": pdf_copied_name,
        "gold_reference_included": gold_included,
        "versions": {
            "schema_version": schema_version,
            "ontology_version": ont_version,
            "skill_version": skill_version,
            "rubric_version": rubric_version,
        },
    }
    (eval_dir / "eval_package.json").write_text(
        json.dumps(pkg_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return eval_dir, pkg_meta


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prepare Milestone 1 evaluation package.")
    parser.add_argument("--extraction", required=True, help="Path to finalized extraction.json.")
    parser.add_argument("--manifest", required=True, help="Path to trusted manifest.json.")
    parser.add_argument("--output-root", default=str(DEFAULT_EVAL_ROOT), help="Evaluation output root.")
    parser.add_argument("--gold", default=None, help="Optional path to human-verified gold_reference.json.")
    parser.add_argument("--pdf", default=None, help="Optional path to authorized source PDF.")
    parser.add_argument("--split", default="dev", choices=["dev", "held_out", "pilot"], help="Benchmark split.")
    args = parser.parse_args(argv)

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


if __name__ == "__main__":
    raise SystemExit(main())
