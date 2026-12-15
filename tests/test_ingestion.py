"""Unit tests for src/ingestion.py using tiny generated synthetic PDFs."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfWriter

from src.cli import main as cli_main
from src.ingestion import build_file_manifest, compute_sha256, prepare_run


def make_synthetic_pdf(path: Path, *, page_count: int = 1, marker: str = "synthetic-v1") -> Path:
    """Create a valid synthetic PDF using pypdf.PdfWriter with configurable pages and metadata."""
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=612, height=792)
    writer.add_metadata(
        {
            "/CreationDate": "D:20261101103000Z",
            "/ModDate": "D:20261102120000Z",
            "/Producer": marker,
        }
    )
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def _fixture_for_filename(filename: str) -> dict:
    data = json.loads(Path("tests/fixtures/synthetic_evidence.json").read_text(encoding="utf-8"))
    data["document_metadata"]["file_name"] = filename
    data["evidence_records"][0]["sources"][0]["file_name"] = filename
    return data


class TestIngestion(unittest.TestCase):
    def test_build_file_manifest_and_dates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = make_synthetic_pdf(Path(tmp) / "sample.pdf", page_count=3)
            manifest, _extractor = build_file_manifest(pdf, "prop-101")
            self.assertEqual(manifest["file_name"], "sample.pdf")
            self.assertEqual(manifest["page_count"], 3)
            self.assertEqual(manifest["property_id"], "prop-101")
            self.assertEqual(manifest["sha256"], compute_sha256(pdf))
            self.assertTrue(manifest["pdf_created_at"].startswith("2026-11-01T10:30:00"))
            self.assertTrue(manifest["pdf_modified_at"].startswith("2026-11-02T12:00:00"))

    def test_same_bytes_different_filename_hits_scoped_cache(self) -> None:
        fixture = _fixture_for_filename("report_a.pdf")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_root = tmp_path / "extracted"
            pdf1 = make_synthetic_pdf(tmp_path / "report_a.pdf", page_count=1)
            run1, manifest1 = prepare_run(pdf1, "prop-1", output_root=out_root)
            self.assertEqual(manifest1["cache_lookup"]["status"], "no_match")

            # Finalize run1 so it becomes a valid completed cache entry
            draft_path = tmp_path / "draft.json"
            draft_path.write_text(json.dumps(fixture), encoding="utf-8")
            rc = cli_main(["finalize", "--draft", str(draft_path), "--manifest", str(run1 / "manifest.json")])
            self.assertEqual(rc, 0)

            # Same bytes, different filename, SAME property_id -> exact_cache_hit
            pdf2 = tmp_path / "report_b_renamed.pdf"
            pdf2.write_bytes(pdf1.read_bytes())
            _run2, manifest2 = prepare_run(pdf2, "prop-1", output_root=out_root)
            self.assertEqual(manifest2["file_manifest"]["sha256"], manifest1["file_manifest"]["sha256"])
            self.assertEqual(manifest2["cache_lookup"]["status"], "exact_cache_hit")

            # Same bytes, DIFFERENT property_id -> must NOT reuse another property's cache
            _run3, manifest3 = prepare_run(pdf2, "prop-2", output_root=out_root)
            self.assertEqual(manifest3["cache_lookup"]["status"], "no_match")

    def test_changed_bytes_same_name_is_not_cache_hit(self) -> None:
        fixture = _fixture_for_filename("inspection.pdf")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_root = tmp_path / "extracted"
            pdf = make_synthetic_pdf(tmp_path / "inspection.pdf", page_count=1, marker="v1")
            run1, _ = prepare_run(pdf, "prop-1", output_root=out_root)

            draft_path = tmp_path / "draft.json"
            draft_path.write_text(json.dumps(fixture), encoding="utf-8")
            self.assertEqual(
                cli_main(["finalize", "--draft", str(draft_path), "--manifest", str(run1 / "manifest.json")]),
                0,
            )

            # Overwrite with different bytes but same filename & page_count
            make_synthetic_pdf(pdf, page_count=1, marker="v2")
            _run2, manifest2 = prepare_run(pdf, "prop-1", output_root=out_root)
            self.assertEqual(manifest2["cache_lookup"]["status"], "metadata_candidate")

    def test_partial_or_failed_prior_run_is_not_cache_hit(self) -> None:
        fixture = _fixture_for_filename("partial.pdf")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            out_root = tmp_path / "extracted"
            pdf = make_synthetic_pdf(tmp_path / "partial.pdf", page_count=1)
            run1, _ = prepare_run(pdf, "prop-1", output_root=out_root)

            # Mark coverage partial
            partial = json.loads(json.dumps(fixture))
            partial["extraction_metadata"]["coverage_status"] = "partial"
            draft_path = tmp_path / "draft.json"
            draft_path.write_text(json.dumps(partial), encoding="utf-8")
            cli_main(["finalize", "--draft", str(draft_path), "--manifest", str(run1 / "manifest.json")])

            _run2, manifest2 = prepare_run(pdf, "prop-1", output_root=out_root)
            self.assertEqual(manifest2["cache_lookup"]["status"], "stale_or_incomplete_match")


if __name__ == "__main__":
    unittest.main()
