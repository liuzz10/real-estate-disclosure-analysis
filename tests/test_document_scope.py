"""Synthetic unit tests for finalized Stage 0 document scope, normalization, overrides, and policies."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from src.cli import main as cli_main
from src.document_scope import classify_document, normalize_filename
from src.ingestion import prepare_run


def _make_pdf_with_title(path: Path, *, title: str | None = None) -> Path:
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    meta = {
        "/CreationDate": "D:20261101103000Z",
        "/ModDate": "D:20261102120000Z",
        "/Producer": "synthetic-scope-test",
    }
    if title is not None:
        meta["/Title"] = title
    writer.add_metadata(meta)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


class TestDocumentScope(unittest.TestCase):
    def test_filename_normalization(self) -> None:
        self.assertEqual(
            normalize_filename("17._Market__Conditions---Advisory   (MCA)-5.PDF"),
            "17. market conditions advisory (mca) 5",
        )
        res = classify_document(file_name="07__HOME---INSPECTION   REPORT.PDF")
        self.assertEqual(res.status, "supported")
        self.assertEqual(res.candidate_document_type, "home_inspection")
        self.assertEqual(res.processing_action, "extract")

    def test_finalized_core_extraction_scope(self) -> None:
        cases = [
            ("123_Main_Home_Inspection_Report.pdf", "home_inspection"),
            ("Termite_WDO_Report.pdf", "pest_wdo"),
            ("Seller_TDS_Signed.pdf", "tds"),
            ("SPQ_Form.pdf", "spq"),
            ("4. [ESD] Exempt Seller Disclosure.pdf", "esd"),
            ("7._LA_AVID.pdf", "avid"),
            ("Natural_Hazard_Disclosure_NHD.pdf", "nhd"),
            ("23. 4_Summary_10570_S_TANTAU_AVE_3592701_JCP.pdf", "nhd"),
            ("Preliminary_Title_Report.pdf", "preliminary_title"),
            ("2. PRELIM-LINKED-titleLOOK.pdf", "preliminary_title"),
            ("HOA_Budget_2026.pdf", "hoa_budget"),
            ("HOA_Reserve_Study_2025.pdf", "hoa_reserve_study"),
            ("15. Required Statement of Fees - Demand (Required Civil Code Sec. 4525).pdf", "hoa_fee_disclosure"),
            ("HOA_Litigation_Disclosure.pdf", "hoa_litigation"),
        ]
        for fname, expected_type in cases:
            res = classify_document(file_name=fname)
            self.assertEqual(res.status, "supported", msg=fname)
            self.assertEqual(res.candidate_document_type, expected_type, msg=fname)
            self.assertEqual(res.priority, "core", msg=fname)
            self.assertEqual(res.processing_action, "extract", msg=fname)
            self.assertTrue(res.extraction_eligible, msg=fname)

    def test_downgraded_hoa_and_supplemental_types_default_to_metadata_only(self) -> None:
        cases = [
            ("HOA_Governing_Docs.pdf", "hoa"),
            ("12. Minutes of Regular Board Meetings (Required Civil Code Sec. 4525).pdf", "hoa_minutes"),
            ("12. Prelim Exception #5 - CC&Rs.pdf", "ccrs"),
            ("HOA_Insurance_Cert.pdf", "hoa_insurance"),
            ("Roof_Inspection_2026.pdf", "roof_inspection"),
            ("Paid_Repair_Invoice_Plumbing.pdf", "repair_invoice"),
            ("05 Termite Work Completed.pdf", "wdo_repair_authorization"),
            ("Building_Permits_Summary.pdf", "permit"),
            ("Property_Profile.pdf", "property_detail"),
        ]
        for fname, expected_type in cases:
            res = classify_document(file_name=fname)
            self.assertEqual(res.status, "supported", msg=fname)
            self.assertEqual(res.candidate_document_type, expected_type, msg=fname)
            self.assertEqual(res.priority, "supplemental", msg=fname)
            self.assertEqual(res.processing_action, "metadata_only", msg=fname)
            self.assertFalse(res.extraction_eligible, msg=fname)

    def test_specificity_overrides_general_types(self) -> None:
        hoa_b = classify_document(file_name="HOA_Budget_2026.pdf")
        self.assertEqual(hoa_b.candidate_document_type, "hoa_budget")
        self.assertEqual(hoa_b.priority, "core")
        self.assertEqual(hoa_b.processing_action, "extract")

        wdo_auth = classify_document(file_name="5. Termite Work Completed Nicolet.pdf")
        self.assertEqual(wdo_auth.candidate_document_type, "wdo_repair_authorization")
        self.assertEqual(wdo_auth.priority, "supplemental")
        self.assertEqual(wdo_auth.processing_action, "metadata_only")

    def test_ignored_types_including_d19_lead_based_paint(self) -> None:
        cases = [
            ("SBSA_Statewide_Buyer_Seller_Advisory.pdf", "local_state_advisory"),
            ("10. Lead-Based Paint and Lead-Based Paint Hazards Disclosure.pdf", "local_state_advisory"),
            ("14. Lead-Based Paint.pdf", "local_state_advisory"),
            ("14. LPD Nicolet.pdf", "local_state_advisory"),
            ("9. Combined Hazard Book.pdf", "local_state_advisory"),
            ("12. Environmental Hazards Combined Booklets Receipt.pdf", "local_state_advisory"),
            ("Agency_Disclosure_AD.pdf", "transaction_document"),
            ("1._MLS-Active.pdf", "mls"),
        ]
        for fname, expected_type in cases:
            res = classify_document(file_name=fname)
            self.assertEqual(res.status, "ignored", msg=fname)
            self.assertEqual(res.candidate_document_type, expected_type, msg=fname)
            self.assertEqual(res.priority, "ignored", msg=fname)
            self.assertEqual(res.processing_action, "skip", msg=fname)
            self.assertFalse(res.extraction_eligible, msg=fname)

    def test_package_word_does_not_override_reliable_specific_type(self) -> None:
        spq_pkg = classify_document(file_name="SPQ_Package.pdf")
        self.assertEqual(spq_pkg.status, "supported")
        self.assertEqual(spq_pkg.candidate_document_type, "spq")
        self.assertEqual(spq_pkg.processing_action, "extract")

        generic_pkg = classify_document(file_name="16 Seller Disclosure Package.pdf")
        self.assertEqual(generic_pkg.status, "needs_review")
        self.assertEqual(generic_pkg.processing_action, "needs_review")
        self.assertIsNotNone(generic_pkg.ambiguity_reason)

    def test_ambiguous_overlapping_and_unmatched_mark_needs_review(self) -> None:
        multi = classify_document(file_name="TDS_and_SPQ_Signed.pdf")
        self.assertEqual(multi.status, "needs_review")
        self.assertEqual(multi.priority, "unknown")
        self.assertEqual(multi.processing_action, "needs_review")

        mixed = classify_document(file_name="Home_Inspection_Cover_Sheet.pdf")
        self.assertEqual(mixed.status, "needs_review")
        self.assertEqual(mixed.processing_action, "needs_review")

        unknown = classify_document(file_name="Scan_0042.pdf")
        self.assertEqual(unknown.status, "needs_review")
        self.assertEqual(unknown.processing_action, "needs_review")

    def test_classification_from_pdf_metadata_when_filename_generic(self) -> None:
        res = classify_document(
            file_name="document_001.pdf",
            pdf_metadata={"title": "Transfer_Disclosure_Statement", "subject": None},
        )
        self.assertEqual(res.status, "supported")
        self.assertEqual(res.candidate_document_type, "tds")
        self.assertEqual(res.processing_action, "extract")
        self.assertIn("pdf_metadata", res.matched_on)

    def test_prepare_and_finalize_skip_ignored_pdf_but_preserve_metadata(self) -> None:
        fixture = json.loads(Path("tests/fixtures/synthetic_evidence.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_root = tmp_path / "extracted"
            ignored_pdf = _make_pdf_with_title(
                tmp_path / "SBSA.pdf",
                title="Statewide Buyer and Seller Advisory",
            )
            run_dir, manifest = prepare_run(ignored_pdf, "prop-1", output_root=out_root)
            self.assertEqual(manifest["document_classification"]["status"], "ignored")
            self.assertEqual(manifest["document_classification"]["processing_action"], "skip")
            self.assertEqual(manifest["cache_lookup"]["status"], "skipped_ignored")
            self.assertEqual(manifest["file_manifest"]["file_name"], "SBSA.pdf")

            draft_path = tmp_path / "draft.json"
            draft_path.write_text(json.dumps(fixture), encoding="utf-8")
            rc = cli_main(["finalize", "--draft", str(draft_path), "--manifest", str(run_dir / "manifest.json")])
            self.assertEqual(rc, 2)
            self.assertFalse((run_dir / "extraction.json").exists())


if __name__ == "__main__":
    unittest.main()
