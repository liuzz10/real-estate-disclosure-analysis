"""Unit tests for src/validation.py covering TEST_PLAN.md synthetic cases."""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path

from src.validation import strict_load_json_text, validate_extraction, validate_file

FIXTURE_PATH = Path("tests/fixtures/synthetic_evidence.json")


def load_base_fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


class TestValidation(unittest.TestCase):
    def test_synthetic_example_passes(self) -> None:
        data = load_base_fixture()
        result = validate_extraction(data)
        self.assertEqual(result.structural_status, "passed", msg=result.errors)
        self.assertEqual(result.coverage_status, "complete")
        self.assertEqual(result.errors, [])

    def test_strict_json_rejects_duplicate_keys_and_nan(self) -> None:
        with self.assertRaises(ValueError):
            strict_load_json_text('{"a": 1, "a": 2}')
        with self.assertRaises(ValueError):
            strict_load_json_text('{"a": NaN}')

    def test_rejects_missing_required_and_extra_cross_doc_field(self) -> None:
        missing = load_base_fixture()
        del missing["document_metadata"]
        res_missing = validate_extraction(missing)
        self.assertEqual(res_missing.structural_status, "failed")

        extra = load_base_fixture()
        extra["source_differences"] = []
        res_extra = validate_extraction(extra)
        self.assertEqual(res_extra.structural_status, "failed")

    def test_rejects_invalid_calendar_date(self) -> None:
        data = load_base_fixture()
        data["document_metadata"]["document_date"] = "2026-02-30"
        res = validate_extraction(data)
        self.assertEqual(res.structural_status, "failed")

    def test_rejects_bool_as_number_and_wrong_types(self) -> None:
        data = load_base_fixture()
        data["normalized_attributes"][0]["value"] = True
        res = validate_extraction(data)
        self.assertEqual(res.structural_status, "failed")

    def test_rejects_unknown_ontology_key_unit_and_enum(self) -> None:
        bad_key = load_base_fixture()
        bad_key["normalized_attributes"][0]["attribute_key"] = "invented_key"
        self.assertEqual(validate_extraction(bad_key).structural_status, "failed")

        bad_unit = load_base_fixture()
        bad_unit["normalized_attributes"][0]["unit"] = "months"
        self.assertEqual(validate_extraction(bad_unit).structural_status, "failed")

        bad_enum = load_base_fixture()
        bad_enum["normalized_attributes"][0].update(
            {
                "attribute_key": "roof_material",
                "value_type": "enum",
                "value": "asbestos_shingle_unknown",
                "unit": None,
            }
        )
        self.assertEqual(validate_extraction(bad_enum).structural_status, "failed")

    def test_rejects_duplicate_ids_orphan_attribute_and_unknown_doc_ref(self) -> None:
        dup_ev = load_base_fixture()
        dup_ev["evidence_records"].append(copy.deepcopy(dup_ev["evidence_records"][0]))
        self.assertEqual(validate_extraction(dup_ev).structural_status, "failed")

        orphan = load_base_fixture()
        orphan["normalized_attributes"][0]["evidence_id"] = "EV-999"
        self.assertEqual(validate_extraction(orphan).structural_status, "failed")

        bad_doc = load_base_fixture()
        bad_doc["evidence_records"][0]["sources"][0]["document_id"] = "DOC-999"
        self.assertEqual(validate_extraction(bad_doc).structural_status, "failed")

        bad_fname = load_base_fixture()
        bad_fname["evidence_records"][0]["sources"][0]["file_name"] = "other.pdf"
        self.assertEqual(validate_extraction(bad_fname).structural_status, "failed")

    def test_rejects_page_bounds_overlap_and_inconsistent_completeness(self) -> None:
        page_zero = load_base_fixture()
        page_zero["evidence_records"][0]["sources"][0]["page"] = 0
        self.assertEqual(validate_extraction(page_zero).structural_status, "failed")

        overlap = load_base_fixture()
        overlap["extraction_metadata"]["unreadable_pages"] = [1]
        self.assertEqual(validate_extraction(overlap).structural_status, "failed")

        incomplete_claim = load_base_fixture()
        incomplete_claim["extraction_metadata"]["pages_reviewed"] = []
        self.assertEqual(validate_extraction(incomplete_claim).structural_status, "failed")

    def test_rejects_manifest_mismatch(self) -> None:
        data = load_base_fixture()
        trusted = {"file_manifest": copy.deepcopy(data["file_manifest"])}
        trusted["file_manifest"]["sha256"] = "1" * 64
        res = validate_extraction(data, trusted_manifest=trusted)
        self.assertEqual(res.structural_status, "failed")

    def test_semantic_guardrails_catch_contradictions(self) -> None:
        absent_inspected = load_base_fixture()
        absent_inspected["evidence_records"][0]["subject_existence"] = "reported_absent"
        absent_inspected["evidence_records"][0]["inspection_status"] = "inspected"
        self.assertEqual(validate_extraction(absent_inspected).structural_status, "failed")

        disclaimer_inspected = load_base_fixture()
        disclaimer_inspected["evidence_records"][0]["inspection_status"] = "inspected"
        disclaimer_inspected["evidence_records"][0]["raw_source_text"] = (
            "Solar panels restrict the inspection of the roofing below. We make no representation of this area."
        )
        self.assertEqual(validate_extraction(disclaimer_inspected).structural_status, "failed")

    def test_sidecar_initializes_reviews_as_unverified(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sidecar_path = Path(tmp) / "sidecar.json"
            result, sidecar = validate_file(FIXTURE_PATH, sidecar_out=sidecar_path)
            self.assertEqual(result.structural_status, "passed")
            self.assertTrue(sidecar_path.is_file())
            self.assertEqual(sidecar["evidence_reviews"][0]["status"], "unverified")
            self.assertEqual(sidecar["attribute_reviews"][0]["status"], "unverified")

    def test_expanded_ontology_attributes_and_missing_values(self) -> None:
        data = load_base_fixture()
        data["normalized_attributes"] = [
            {
                "attribute_id": "AT-001",
                "evidence_id": "EV-001",
                "attribute_key": "hvac_age",
                "value_type": "number",
                "value": 12,
                "unit": "years",
                "qualifier": "approximate",
                "as_of_date": "2026-11-01",
                "component_scope": "furnace",
                "location": [],
            },
            {
                "attribute_id": "AT-002",
                "evidence_id": "EV-001",
                "attribute_key": "water_heater_age",
                "value_type": "number",
                "value": 8,
                "unit": "years",
                "qualifier": "exact",
                "as_of_date": "2026-11-01",
                "component_scope": "water_heater",
                "location": [],
            },
            {
                "attribute_id": "AT-003",
                "evidence_id": "EV-001",
                "attribute_key": "roof_replacement_recommended",
                "value_type": "boolean",
                "value": True,
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": "roof",
                "location": [],
            },
            {
                "attribute_id": "AT-004",
                "evidence_id": "EV-001",
                "attribute_key": "active_termite_infestation_reported",
                "value_type": "boolean",
                "value": True,
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-005",
                "evidence_id": "EV-001",
                "attribute_key": "fumigation_recommended",
                "value_type": "boolean",
                "value": False,
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-006",
                "evidence_id": "EV-001",
                "attribute_key": "hoa_reserve_balance",
                "value_type": "number",
                "value": 245000.5,
                "unit": "USD",
                "qualifier": "exact",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-007",
                "evidence_id": "EV-001",
                "attribute_key": "hoa_total_units",
                "value_type": "integer",
                "value": 48,
                "unit": "units",
                "qualifier": "exact",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-008",
                "evidence_id": "EV-001",
                "attribute_key": "water_supply_type",
                "value_type": "enum",
                "value": "public_municipal",
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-009",
                "evidence_id": "EV-001",
                "attribute_key": "sewage_system_type",
                "value_type": "enum",
                "value": "public_sewer",
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": None,
                "location": [],
            },
            {
                "attribute_id": "AT-010",
                "evidence_id": "EV-001",
                "attribute_key": "central_ac_present",
                "value_type": "boolean",
                "value": True,
                "unit": None,
                "qualifier": "reported",
                "as_of_date": "2026-11-01",
                "component_scope": "hvac",
                "location": [],
            },
        ]
        res = validate_extraction(data)
        self.assertEqual(res.structural_status, "passed", msg=res.errors)

        # Missing attributes (empty list) is valid when evidence has no mappable ontology keys
        no_attrs = load_base_fixture()
        no_attrs["normalized_attributes"] = []
        self.assertEqual(validate_extraction(no_attrs).structural_status, "passed")

        # Null attribute value must be rejected (missing values are omitted, never null)
        null_val = copy.deepcopy(data)
        null_val["normalized_attributes"][0]["value"] = None
        self.assertEqual(validate_extraction(null_val).structural_status, "failed")

        # Negative reserve balance or non-positive hoa_total_units must be rejected
        neg_bal = copy.deepcopy(data)
        neg_bal["normalized_attributes"][5]["value"] = -100
        self.assertEqual(validate_extraction(neg_bal).structural_status, "failed")

        zero_units = copy.deepcopy(data)
        zero_units["normalized_attributes"][6]["value"] = 0
        self.assertEqual(validate_extraction(zero_units).structural_status, "failed")


if __name__ == "__main__":
    unittest.main()
