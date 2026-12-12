#!/usr/bin/env python3
"""Validate Hatch Home Layer 1 property evidence JSON."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


REQUIRED_TOP_LEVEL = {
    "schema_version",
    "property",
    "documents",
    "evidence_records",
    "evidence_relationships",
    "repair_events",
    "quoted_amounts",
    "source_differences",
    "missing_information",
    "hoa",
    "system_components",
    "extraction_metadata",
}

ARRAY_FIELDS_BY_COLLECTION = {
    "evidence": ["related_topics", "location", "component", "source_classifications", "sources"],
    "repair_event": ["location", "component", "related_evidence_ids", "related_amount_ids", "sources"],
    "system_component": ["location", "related_evidence_ids", "sources"],
}

NON_SUBJECT_SUBCATEGORY_VALUES = {
    "seller_disclosure",
    "seller_disclosures",
    "inspection_report",
    "wdo_report",
    "pest_history_disclosure",
    "section_i",
    "section_ii",
    "section_1",
    "section_2",
    "further_inspection",
    "repair_authorization",
    "work_authorization",
    "completion",
    "clearance",
    "invoice",
    "estimate",
    "quote",
}


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def find_nulls(value: Any, path: str = "$") -> list[str]:
    if value is None:
        return [path]
    if isinstance(value, dict):
        found: list[str] = []
        for key, child in value.items():
            found.extend(find_nulls(child, f"{path}.{key}"))
        return found
    if isinstance(value, list):
        found = []
        for index, child in enumerate(value):
            found.extend(find_nulls(child, f"{path}[{index}]"))
        return found
    return []


def duplicate_ids(records: list[dict[str, Any]], key: str) -> list[str]:
    seen: set[str] = set()
    dupes: list[str] = []
    for record in records:
        value = record.get(key)
        if not isinstance(value, str):
            continue
        if value in seen:
            dupes.append(value)
        seen.add(value)
    return sorted(set(dupes))


def ids_from(records: list[Any], key: str) -> set[str]:
    return {
        record.get(key)
        for record in records
        if isinstance(record, dict) and isinstance(record.get(key), str)
    }


def validate_with_jsonschema(data: Any, schema_path: Path) -> list[str]:
    try:
        from jsonschema import Draft202012Validator
    except Exception:
        return [f"jsonschema package not installed; skipped schema validation against {schema_path}"]

    schema = load_json(schema_path)
    validator = Draft202012Validator(schema)
    errors = []
    for error in sorted(validator.iter_errors(data), key=lambda item: list(item.path)):
        location = "$" + "".join(f"[{part!r}]" if isinstance(part, int) else f".{part}" for part in error.path)
        errors.append(f"{location}: {error.message}")
    return errors


def validate_id_collection(
    errors: list[str],
    collection_name: str,
    records: list[Any],
    key: str,
    pattern: str,
) -> None:
    dict_records = [record for record in records if isinstance(record, dict)]
    for dupe in duplicate_ids(dict_records, key):
        errors.append(f"{collection_name}: duplicate {key} {dupe}")
    for record in records:
        value = record.get(key) if isinstance(record, dict) else None
        if not isinstance(value, str) or not re.match(pattern, value):
            errors.append(f"{collection_name}: invalid {key} {value!r}")


def validate_array_fields(
    errors: list[str],
    collection_label: str,
    record_id: str,
    record: dict[str, Any],
    fields: list[str],
) -> None:
    for field in fields:
        value = record.get(field)
        if not isinstance(value, list):
            errors.append(f"{collection_label} {record_id}: {field} must be an array")


def validate_sources(
    errors: list[str],
    doc_ids: set[str],
    container_name: str,
    record_id: str,
    sources: Any,
) -> None:
    if not isinstance(sources, list):
        errors.append(f"{container_name} {record_id}: sources must be a list")
        return
    for source in sources:
        if not isinstance(source, dict):
            errors.append(f"{container_name} {record_id}: source must be an object")
            continue
        document_id = source.get("document_id")
        if document_id not in doc_ids:
            errors.append(f"{container_name} {record_id}: unknown source document_id {document_id!r}")


def validate_hoa_sources(
    errors: list[str],
    doc_ids: set[str],
    evidence_ids: set[str],
    hoa: Any,
) -> None:
    if not isinstance(hoa, dict):
        return
    validate_sources(errors, doc_ids, "hoa", "top-level", hoa.get("sources", []))

    def check_summary_items(items: Any, path: str) -> None:
        if not isinstance(items, list):
            errors.append(f"{path}: must be an array")
            return
        for index, item in enumerate(items):
            item_path = f"{path}[{index}]"
            if not isinstance(item, dict):
                errors.append(f"{item_path}: must be an object")
                continue
            validate_sources(errors, doc_ids, item_path, "sources", item.get("sources", []))
            related_ids = item.get("related_evidence_ids", [])
            if not isinstance(related_ids, list):
                errors.append(f"{item_path}: related_evidence_ids must be an array")
                continue
            for evidence_id in related_ids:
                if evidence_id not in evidence_ids:
                    errors.append(f"{item_path}: unknown related_evidence_id {evidence_id!r}")

    for key in [
        "special_assessments",
        "pending_assessments",
        "budget_records",
        "litigation",
        "meeting_minutes",
        "capital_projects",
        "maintenance_responsibilities",
    ]:
        check_summary_items(hoa.get(key, []), f"hoa.{key}")

    restrictions = hoa.get("restrictions", {})
    if isinstance(restrictions, dict):
        for key in ["rental", "pet", "parking", "architectural", "other"]:
            check_summary_items(restrictions.get(key, []), f"hoa.restrictions.{key}")


def _stated_limit_phrase(record: dict[str, Any]) -> str:
    """The disclaimer a record states, if any, else "".

    Generic inspection-report vocabulary for withheld coverage. A phrase belongs
    here only if any report would use it to disclaim an area; nothing here is
    copied from a package. The `restrict`/`obstruct` entries carry "the
    inspection" with them, so a restricted *drain* or an obstructed *vent* --
    physical findings rather than coverage statements -- does not match.

    Phrases about an undetermined cause are deliberately absent. "We were unable
    to determine why" follows an observation the inspector did make: the floor was
    walked and the slope was seen, and only the explanation is missing. That is a
    limit on the diagnosis, not on the coverage, and matching it would relabel
    examined subjects as unexamined.
    """
    phrases = (
        "make no representation",
        "makes no representation",
        "no representation is made",
        "not covered by this inspection",
        "excluded from this report",
        "excluded from this inspection",
        "beyond the scope of this inspection",
        "outside the scope of this inspection",
        "no access was available",
        "not accessible at the time",
        "was not accessible",
        "could not be inspected",
        "prevented inspection",
        "limited the inspection",
        "limits the inspection",
        "restrict the inspection",
        "restricts the inspection",
        "restricted the inspection",
        "obstructed the inspection",
        "obstructs the inspection",
    )
    haystack = " ".join(
        str(record.get(field) or "")
        for field in ("normalized_fact", "raw_source_text", "recommendation")
    ).lower()
    for phrase in phrases:
        if phrase in haystack:
            return phrase
    return ""


def validate_semantic_fields(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Checks on the fields downstream layers score from.

    These three carry judgements no later layer can recover from the text. Layer 2
    reads `statement_polarity` to tell an observed defect from a stated absence,
    and Layer 3 reads `inspection_status` to tell an examination from a mention
    and `subject_existence` to tell an absent feature from an unexamined one. A
    record that leaves one unset silently falls back to keyword guessing, which
    has misread "the report states the absence of any water leakage" as an
    observed leak and "no preliminary list of defects exists" as no association.
    """
    errors: list[str] = []
    warnings: list[str] = []

    records = data.get("evidence_records", [])
    if not isinstance(records, list):
        return errors, warnings

    version = str(data.get("schema_version") or "")
    # Only demanded from 1.2 onward: earlier files predate the fields.
    required = version >= "1.2"

    missing_polarity: list[str] = []
    missing_existence: list[str] = []
    unset_inspection: list[str] = []
    contradictions: list[str] = []

    professional_types = {
        "inspector_observation",
        "specialist_observation",
        "professional_opinion",
    }

    for record in records:
        if not isinstance(record, dict):
            continue
        evidence_id = str(record.get("evidence_id") or "?")
        polarity = str(record.get("statement_polarity") or "").strip().lower()
        existence = str(record.get("subject_existence") or "").strip().lower()
        inspection = str(record.get("inspection_status") or "").strip().lower()

        if polarity in ("", "none"):
            missing_polarity.append(evidence_id)
        if existence == "":
            missing_existence.append(evidence_id)

        # A professional record describing a subject should say whether that
        # subject was examined; "none" leaves it counted as neither.
        if (
            str(record.get("statement_type") or "") in professional_types
            and inspection in ("", "none")
        ):
            unset_inspection.append(evidence_id)

        # A source cannot both state a feature is absent and report examining it.
        if existence == "reported_absent" and inspection in {
            "inspected",
            "partially_inspected",
        }:
            contradictions.append(
                f"{evidence_id} is subject_existence=reported_absent but "
                f"inspection_status={inspection}"
            )

        # A record cannot report full examination while also disclaiming part of
        # the subject. Reports rarely write "not inspected"; they disclaim the
        # area instead, and that sentence often lands in `recommendation` while
        # `inspection_status` stays `inspected`. Layer 3 reads coverage from
        # inspection_status alone, so the limit then becomes invisible and the
        # section scores as though nothing was withheld.
        #
        # This compares two Layer 1 fields against each other. It does not
        # reclassify anything from prose: the disclaimer is quoted from the
        # source, and the check only reports that the two fields disagree.
        if inspection == "inspected":
            disclaimer = _stated_limit_phrase(record)
            if disclaimer:
                contradictions.append(
                    f"{evidence_id} is inspection_status=inspected but states a "
                    f"limit ({disclaimer!r}); a disclaimed area is "
                    f"partially_inspected or inaccessible, and Layer 3 reads "
                    f"coverage from inspection_status alone"
                )

    def _report(bucket: list[str], label: str) -> None:
        if not bucket:
            return
        message = f"{len(bucket)} evidence records {label}: {bucket[:5]}"
        (errors if required else warnings).append(message)

    _report(missing_polarity, "have no statement_polarity, so Layer 2 will guess negation from keywords")
    _report(missing_existence, "have no subject_existence, so Layer 3 cannot tell an absent feature from an unexamined one")

    if unset_inspection:
        warnings.append(
            f"{len(unset_inspection)} professional records leave inspection_status unset, "
            f"so Layer 3 counts them as neither examined nor limited: {unset_inspection[:5]}"
        )

    errors.extend(contradictions)
    return errors, warnings


def validate_references(data: dict[str, Any]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    documents = data.get("documents", [])
    evidence_records = data.get("evidence_records", [])
    evidence_relationships = data.get("evidence_relationships", [])
    repair_events = data.get("repair_events", [])
    quoted_amounts = data.get("quoted_amounts", [])
    source_differences = data.get("source_differences", [])
    missing_information = data.get("missing_information", [])
    system_components = data.get("system_components", [])

    for collection_name, records, key, pattern in [
        ("documents", documents, "document_id", r"^DOC-\d{3,}$"),
        ("evidence_records", evidence_records, "evidence_id", r"^EV-\d{3,}$"),
        ("evidence_relationships", evidence_relationships, "relationship_id", r"^REL-\d{3,}$"),
        ("repair_events", repair_events, "repair_id", r"^REP-\d{3,}$"),
        ("quoted_amounts", quoted_amounts, "amount_id", r"^AMT-\d{3,}$"),
        ("source_differences", source_differences, "difference_id", r"^DIFF-\d{3,}$"),
        ("missing_information", missing_information, "missing_id", r"^MISS-\d{3,}$"),
        ("system_components", system_components, "component_id", r"^CMP-\d{3,}$"),
    ]:
        if isinstance(records, list):
            validate_id_collection(errors, collection_name, records, key, pattern)

    doc_ids = ids_from(documents, "document_id")
    evidence_ids = ids_from(evidence_records, "evidence_id")
    amount_ids = ids_from(quoted_amounts, "amount_id")

    for record in evidence_records:
        if not isinstance(record, dict):
            continue
        record_id = str(record.get("evidence_id"))
        validate_array_fields(errors, "evidence", record_id, record, ARRAY_FIELDS_BY_COLLECTION["evidence"])
        validate_sources(errors, doc_ids, "evidence", record_id, record.get("sources"))
        if record.get("category") == "seller_disclosures":
            errors.append(f"evidence {record_id}: category must describe the subject, not seller_disclosures")
        subcategory = str(record.get("subcategory", "")).strip().lower()
        if subcategory in NON_SUBJECT_SUBCATEGORY_VALUES:
            warnings.append(
                f"evidence {record_id}: subcategory {subcategory!r} mixes source/report/workflow "
                "metadata with the property subject; use a subject/topic subcategory and move the "
                "metadata to statement_type, source_classifications, item_number, inspection_status, "
                "repair_events, quoted_amounts, or sources"
            )
        if record.get("status") == "stated":
            warnings.append(f"evidence {record_id}: status='stated' is deprecated; use claim_response and claim_certainty")

    for relationship in evidence_relationships:
        if not isinstance(relationship, dict):
            continue
        relationship_id = str(relationship.get("relationship_id"))
        for field in ["from_evidence_id", "to_evidence_id"]:
            evidence_id = relationship.get(field)
            if evidence_id not in evidence_ids:
                errors.append(f"relationship {relationship_id}: unknown {field} {evidence_id!r}")

    for repair in repair_events:
        if not isinstance(repair, dict):
            continue
        repair_id = str(repair.get("repair_id"))
        validate_array_fields(errors, "repair_event", repair_id, repair, ARRAY_FIELDS_BY_COLLECTION["repair_event"])
        validate_sources(errors, doc_ids, "repair_event", repair_id, repair.get("sources", []))
        for evidence_id in repair.get("related_evidence_ids", []):
            if evidence_id not in evidence_ids:
                errors.append(f"repair_event {repair_id}: unknown related_evidence_id {evidence_id!r}")
        for amount_id in repair.get("related_amount_ids", []):
            if amount_id not in amount_ids:
                errors.append(f"repair_event {repair_id}: unknown related_amount_id {amount_id!r}")

    for amount in quoted_amounts:
        if not isinstance(amount, dict):
            continue
        amount_id = str(amount.get("amount_id"))
        validate_sources(errors, doc_ids, "amount", amount_id, amount.get("sources"))
        parent_id = amount.get("parent_amount_id")
        if parent_id != "none":
            if parent_id not in amount_ids:
                errors.append(f"amount {amount_id}: unknown parent_amount_id {parent_id!r}")
            if parent_id == amount_id:
                errors.append(f"amount {amount_id}: parent_amount_id cannot reference itself")

    for diff in source_differences:
        if not isinstance(diff, dict):
            continue
        diff_id = str(diff.get("difference_id"))
        for evidence_id in diff.get("evidence_ids", []):
            if evidence_id not in evidence_ids:
                errors.append(f"difference {diff_id}: unknown evidence_id {evidence_id!r}")
        if diff.get("resolution") != "none":
            errors.append(f"difference {diff_id}: resolution must be exactly 'none'")

    for missing in missing_information:
        if not isinstance(missing, dict):
            continue
        missing_id = str(missing.get("missing_id"))
        for document_id in missing.get("referenced_by", []):
            if document_id not in doc_ids:
                errors.append(f"missing_information {missing_id}: unknown referenced_by document_id {document_id!r}")

    validate_hoa_sources(errors, doc_ids, evidence_ids, data.get("hoa", {}))

    for component in system_components:
        if not isinstance(component, dict):
            continue
        component_id = str(component.get("component_id"))
        validate_array_fields(errors, "system_component", component_id, component, ARRAY_FIELDS_BY_COLLECTION["system_component"])
        validate_sources(errors, doc_ids, "system_component", component_id, component.get("sources", []))
        for evidence_id in component.get("related_evidence_ids", []):
            if evidence_id not in evidence_ids:
                errors.append(f"system_component {component_id}: unknown related_evidence_id {evidence_id!r}")

    metadata = data.get("extraction_metadata", {})
    if isinstance(metadata, dict):
        if metadata.get("files_reviewed") != len(documents):
            warnings.append(
                f"extraction_metadata.files_reviewed is {metadata.get('files_reviewed')}, "
                f"but documents length is {len(documents)}"
            )
        if metadata.get("records_extracted") != len(evidence_records):
            warnings.append(
                f"extraction_metadata.records_extracted is {metadata.get('records_extracted')}, "
                f"but evidence_records length is {len(evidence_records)}"
            )
        actual_ocr = sum(1 for doc in documents if isinstance(doc, dict) and doc.get("ocr_required") is True)
        if metadata.get("documents_with_ocr") != actual_ocr:
            warnings.append(
                f"extraction_metadata.documents_with_ocr is {metadata.get('documents_with_ocr')}, "
                f"but {actual_ocr} documents have ocr_required=true"
            )

    for location in find_nulls(data):
        errors.append(f"{location}: null is not allowed; use 'none' for unavailable scalar values")

    return errors, warnings


def run_self_test() -> int:
    """Verify the coverage-contradiction check on synthetic records.

    The disclaimer check is the one rule here that reads prose, so it is the one
    that can drift into guessing. These cases pin both directions: a withheld
    area must be caught, and an examination that merely lacks an explanation must
    be left alone.
    """
    print("Running validate_evidence self-test")
    failures = 0

    def _semantic(records: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
        return validate_semantic_fields(
            {"schema_version": "1.2", "evidence_records": records}
        )

    def _base(**overrides: Any) -> dict[str, Any]:
        record = {
            "evidence_id": "EV-001",
            "statement_type": "inspector_observation",
            "statement_polarity": "affirmative",
            "subject_existence": "reported_present",
            "inspection_status": "inspected",
            "normalized_fact": "",
            "raw_source_text": "",
            "recommendation": "none",
        }
        record.update(overrides)
        return record

    # A disclaimed area reported as fully inspected is the contradiction this
    # check exists for: Layer 3 reads coverage from inspection_status alone, so
    # the limit would otherwise vanish.
    errors, _ = _semantic([_base(
        raw_source_text=(
            "Solar panels on the roof restrict the inspection of the roofing "
            "below these components. We make no representation of this area."
        ),
    )])
    if not any("states a limit" in item for item in errors):
        print("  FAIL  a disclaimed area reported as inspected was not caught")
        failures += 1
    else:
        print("  ok    a disclaimed area reported as inspected is an error")

    # The same disclaimer filed only in `recommendation` must still be caught:
    # that is where it lands when the extractor treats it as a next step.
    errors, _ = _semantic([_base(
        normalized_fact="Inspector reported on the roof covering",
        recommendation="We make no representation of this area.",
    )])
    if not any("states a limit" in item for item in errors):
        print("  FAIL  a disclaimer filed under recommendation was not caught")
        failures += 1
    else:
        print("  ok    a disclaimer filed under recommendation is still caught")

    # Reverse test: an undetermined cause is not a coverage limit. The inspector
    # walked the floor and saw the slope; only the explanation is missing.
    errors, _ = _semantic([_base(
        normalized_fact="Inspector observed sloping floors and could not determine why",
        raw_source_text=(
            "Some of the floors in the living room are sloping. We were unable "
            "to determine why."
        ),
    )])
    if any("states a limit" in item for item in errors):
        print("  FAIL  an undetermined cause was misread as a coverage limit")
        failures += 1
    else:
        print("  ok    an undetermined cause is not treated as a coverage limit")

    # Reverse test: a record that already declares the limit is consistent and
    # must not be flagged, or the check would penalise correct extraction.
    errors, _ = _semantic([_base(
        inspection_status="inaccessible",
        raw_source_text="Panels restrict the inspection of the roofing below.",
    )])
    if any("states a limit" in item for item in errors):
        print("  FAIL  a correctly labelled limit was flagged as a contradiction")
        failures += 1
    else:
        print("  ok    a correctly labelled limit passes")

    # Reverse test: a physical obstruction is a finding, not a coverage
    # statement. "Obstructed" alone must not trip the check.
    errors, _ = _semantic([_base(
        normalized_fact="Inspector observed the downspout is obstructed by debris",
        raw_source_text="The downspout is obstructed by debris and leaves.",
    )])
    if any("states a limit" in item for item in errors):
        print("  FAIL  an obstructed component was misread as an obstructed inspection")
        failures += 1
    else:
        print("  ok    an obstructed component is a finding, not a coverage limit")

    print()
    if failures:
        print(f"SELF-TEST FAILED ({failures} failing)")
        return 1
    print("SELF-TEST PASSED")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "json_path",
        type=Path,
        nargs="?",
        help="Path to property_evidence.json",
    )
    parser.add_argument(
        "--schema",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "schemas" / "property_evidence.schema.json",
        help="Path to property_evidence.schema.json",
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run the built-in guard checks",
    )
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if args.json_path is None:
        parser.error("json_path is required unless --self-test is given")

    try:
        data = load_json(args.json_path)
    except Exception as exc:
        print(f"ERROR: could not load JSON: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data, dict):
        errors.append("top-level JSON value must be an object")
    else:
        missing = REQUIRED_TOP_LEVEL - set(data)
        extra = set(data) - REQUIRED_TOP_LEVEL
        for key in sorted(missing):
            errors.append(f"missing top-level key: {key}")
        for key in sorted(extra):
            errors.append(f"unexpected top-level key: {key}")

    if not errors:
        schema_results = validate_with_jsonschema(data, args.schema)
        for result in schema_results:
            if result.startswith("jsonschema package not installed"):
                warnings.append(result)
            else:
                errors.append(result)

    if isinstance(data, dict):
        ref_errors, ref_warnings = validate_references(data)
        errors.extend(ref_errors)
        warnings.extend(ref_warnings)

        semantic_errors, semantic_warnings = validate_semantic_fields(data)
        errors.extend(semantic_errors)
        warnings.extend(semantic_warnings)

    for warning in warnings:
        print(f"WARNING: {warning}", file=sys.stderr)

    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print(
        json.dumps(
            {
                "ok": True,
                "schema_version": data.get("schema_version"),
                "documents": len(data.get("documents", [])),
                "evidence_records": len(data.get("evidence_records", [])),
                "evidence_relationships": len(data.get("evidence_relationships", [])),
                "repair_events": len(data.get("repair_events", [])),
                "quoted_amounts": len(data.get("quoted_amounts", [])),
                "source_differences": len(data.get("source_differences", [])),
                "missing_information": len(data.get("missing_information", [])),
                "system_components": len(data.get("system_components", [])),
                "warnings": warnings,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
