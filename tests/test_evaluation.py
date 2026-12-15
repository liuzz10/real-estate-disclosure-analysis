"""Synthetic unit tests for Milestone 1 evaluation prep, deterministic scoring, and import."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from src.cli import main as cli_main
from src.eval_deterministic import evaluate_deterministic
from src.eval_import import import_evaluation_result, validate_evaluation_result
from src.eval_prep import prepare_evaluation_package
from src.ingestion import prepare_run

FIXTURE_PATH = Path("tests/fixtures/synthetic_evidence.json")


def _make_pdf(path: Path) -> Path:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.add_metadata({"/CreationDate": "D:20261101103000Z", "/Producer": "eval-test"})
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def _make_sample_judge_result(pkg_meta: dict, *, tier: str = "llm_judge") -> dict:
    return {
        "evaluation_version": "0.1-draft",
        "rubric_version": pkg_meta["versions"]["rubric_version"],
        "schema_version": pkg_meta["versions"]["schema_version"],
        "ontology_version": pkg_meta["versions"]["ontology_version"],
        "skill_version": pkg_meta["versions"]["skill_version"],
        "document_id_local": pkg_meta["document_id_local"],
        "source_sha256": pkg_meta["source_sha256"],
        "evaluation_mode": pkg_meta["evaluation_mode"],
        "verification_tier": tier,
        "evaluator": {
            "provider": "openai" if tier == "llm_judge" else "human",
            "model": "gpt-5" if tier == "llm_judge" else None,
            "extractor_model": "claude-sonnet",
            "reviewer_id": None if tier == "llm_judge" else "owner-joy",
        },
        "evaluated_at": "2026-12-14T16:30:00Z",
        "deterministic_checks": {
            "structural_status": "passed",
            "coverage_status": "complete",
            "error_count": 0,
            "warning_count": 0,
        },
        "denominators": {
            "audited_extracted_evidence": 1,
            "reference_evidence": 0,
            "extracted_p0_attributes": 1,
            "reference_p0_attributes": 0,
            "reference_p1_facts": 0,
            "extracted_attributes_total": 1,
            "pages_total": 1,
            "pages_reviewed": 1,
        },
        "metrics": {
            "evidence_precision": 1.0,
            "evidence_recall": None,
            "source_attribution_accuracy": 1.0,
            "p0_feature_precision": 1.0,
            "p0_feature_recall": None,
            "p1_material_fact_coverage": None,
            "normalization_accuracy": 1.0,
            "latency_seconds": 12.5,
            "input_tokens": None,
            "output_tokens": None,
            "cost_usd": None,
            "cost_per_correct_p0_usd": None,
        },
        "rubric_scores": {
            "evidence_grounding_and_fidelity": 5,
            "p0_feature_completeness": 5,
            "normalization_accuracy": 5,
            "p1_material_risk_preservation": 5,
            "token_efficiency_and_noise_filtering": 5,
        },
        "error_counts": {
            "critical_factual_errors": 0,
            "unsupported_claims": 0,
            "major_errors": 0,
            "minor_errors": 0,
            "ontology_gaps": 0,
            "source_unreadable_flags": 0,
            "evaluation_uncertainties": 0,
        },
        "findings": [],
        "overall_verdict": "pass",
    }


class TestEvaluationModule(unittest.TestCase):
    def _prepare_synthetic_run_and_eval(self, tmp_path: Path, *, with_gold: bool = False):
        pdf = _make_pdf(tmp_path / "Home_Inspection_Report.pdf")
        run_dir, manifest = prepare_run(pdf, "eval-prop-1", output_root=tmp_path / "extracted")
        fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
        fixture["document_metadata"]["file_name"] = pdf.name
        fixture["evidence_records"][0]["sources"][0]["file_name"] = pdf.name
        draft_path = tmp_path / "draft.json"
        draft_path.write_text(json.dumps(fixture), encoding="utf-8")
        self.assertEqual(
            cli_main(["finalize", "--draft", str(draft_path), "--manifest", str(run_dir / "manifest.json")]),
            0,
        )

        gold_path = None
        if with_gold:
            gold_path = tmp_path / "gold_reference.json"
            gold_path.write_text(json.dumps({"annotated_pages": [1], "expected_p0": ["roof_age"]}), encoding="utf-8")

        eval_dir, pkg_meta = prepare_evaluation_package(
            extraction_path=run_dir / "extraction.json",
            manifest_path=run_dir / "manifest.json",
            output_root=tmp_path / "evaluation",
            gold_reference_path=gold_path,
            source_pdf_path=pdf,
            benchmark_split="held_out" if with_gold else "dev",
        )
        return eval_dir, pkg_meta

    def test_eval_prep_and_deterministic_scoring(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            eval_dir, pkg_meta = self._prepare_synthetic_run_and_eval(tmp_path, with_gold=True)
            self.assertEqual(pkg_meta["evaluation_mode"], "reference_based")
            self.assertEqual(pkg_meta["benchmark_split"], "held_out")
            self.assertTrue((eval_dir / "gold_reference.json").is_file())
            self.assertTrue((eval_dir / "rubric.yaml").is_file())
            self.assertTrue((eval_dir / "judge_prompt.md").is_file())

            det_res, det_path = evaluate_deterministic(eval_dir)
            self.assertTrue(det_path.is_file())
            self.assertEqual(det_res["verification_tier"], "deterministic")
            self.assertEqual(det_res["deterministic_checks"]["structural_status"], "passed")
            self.assertEqual(det_res["denominators"]["extracted_p0_attributes"], 1)
            self.assertIsNone(det_res["metrics"]["evidence_recall"])
            self.assertEqual(det_res["overall_verdict"], "needs_human_review")

    def test_import_separates_llm_judge_and_human_verified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            eval_dir, pkg_meta = self._prepare_synthetic_run_and_eval(tmp_path, with_gold=False)

            judge_file = tmp_path / "judge_out.json"
            judge_file.write_text(json.dumps(_make_sample_judge_result(pkg_meta, tier="llm_judge")), encoding="utf-8")
            j_path, _ = import_evaluation_result(eval_dir=eval_dir, result_path=judge_file)
            self.assertEqual(j_path.name, "judge_openai_gpt-5.json")

            human_file = tmp_path / "human_out.json"
            human_file.write_text(json.dumps(_make_sample_judge_result(pkg_meta, tier="human_verified")), encoding="utf-8")
            h_path, _ = import_evaluation_result(eval_dir=eval_dir, result_path=human_file)
            self.assertEqual(h_path.name, "human_owner-joy.json")
            self.assertTrue(j_path.is_file() and h_path.is_file())

    def test_import_rejects_zero_denom_non_null_and_version_or_hash_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            eval_dir, pkg_meta = self._prepare_synthetic_run_and_eval(tmp_path, with_gold=False)

            # 1. Zero-denominator metric must be null, never 1.0
            bad_zero = _make_sample_judge_result(pkg_meta)
            bad_zero["metrics"]["evidence_recall"] = 1.0
            errs = validate_evaluation_result(bad_zero, eval_package=pkg_meta)
            self.assertTrue(any("Zero-denominator" in e for e in errs), msg=errs)

            # 2. Critical factual error cannot pass
            bad_crit = _make_sample_judge_result(pkg_meta)
            bad_crit["error_counts"]["critical_factual_errors"] = 1
            errs_crit = validate_evaluation_result(bad_crit, eval_package=pkg_meta)
            self.assertTrue(any("Critical/unsupported" in e for e in errs_crit), msg=errs_crit)

            # 3. Source sha256 mismatch
            bad_sha = _make_sample_judge_result(pkg_meta)
            bad_sha["source_sha256"] = "f" * 64
            errs_sha = validate_evaluation_result(bad_sha, eval_package=pkg_meta)
            self.assertTrue(any("source_sha256" in e for e in errs_sha), msg=errs_sha)

            # 4. Ontology version mismatch
            bad_ont = _make_sample_judge_result(pkg_meta)
            bad_ont["ontology_version"] = "0.1-draft"
            errs_ont = validate_evaluation_result(bad_ont, eval_package=pkg_meta)
            self.assertTrue(any("ontology_version" in e for e in errs_ont), msg=errs_ont)


if __name__ == "__main__":
    unittest.main()
