#!/usr/bin/env python3
"""Extract Layer 3 per-section metrics from one property's Layer 1 + Layer 2 output.

Usage:
    python3 extract_metrics.py <property_evidence.json> [property_analysis.json]
                               [--out property_metrics.json]
    python3 extract_metrics.py --self-test

Reads both Layer 1 and Layer 2 and writes neither. The emitted
`property_metrics.json` is the sole data source for the Layer 3 HTML: the
renderer computes nothing, so the numbers a reader sees are exactly the numbers
recorded here and can be audited against this file.

Standard library only, so anyone can run it without installing anything.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from guidance_model import (  # noqa: E402
    APPLIES,
    NOT_APPLICABLE,
    SCHEMA_VERSION,
    UNDETERMINED,
    CONDITION_BANDS,
    DISCLOSURE_BANDS,
    COMPONENT_TERMS,
    EXPECTED_COVERAGE,
    band_for,
    condition_band_for,
    build_condition_axis,
    build_disclosure_axis,
    build_key_factors,
    covered_components,
    expected_components,
    expected_source,
    is_inspection_limitation_record,
    is_low_confidence_record,
    is_professional_record,
    is_roof_component,
    is_seller_record,
    is_uncertain_record,
    normalize_property_type,
    scores_condition,
    section_applicability,
    summarize_remaining_life,
)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def property_value(value: Any) -> Any:
    """The value a Layer 1 property field carries, whichever form it takes.

    The schema allows a property field to be a bare scalar or a list of
    `{value, sources, notes}` entries, and both appear in practice: one package
    records `"apn": "205-58-037"` and another `"apn": [{"value": "501-108-36",
    "sources": [...]}]`. Layer 3 reads these for cohort keys, which are compared
    across properties, so it needs the value itself rather than a rendering of
    it — `str()` on the wrapped form yields the whole JSON structure, which
    silently became the cohort key on the first package that used it.

    Where sources disagree, the first entry is taken: Layer 1 orders them and
    resolving a disagreement is not this layer's role.
    """
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict) and item.get("value") is not None:
                return item["value"]
            if item is not None:
                return item
        return None
    if isinstance(value, dict):
        return value.get("value")
    if value == "none":
        return None
    return value


def property_text(prop: dict[str, Any], key: str) -> str:
    """A property field as a trimmed string, unwrapped."""
    return _text(property_value(prop.get(key)))


_COUNTY_IN_ADDRESS = re.compile(r",\s*([A-Z][A-Za-z .'-]+?)\s+County\b")
# A ZIP is matched from the end of the address, because a street number can also
# be five digits: "36122 Example Dr, Fremont, CA 94536" yields 36122 when scanned
# from the left. Anchoring to the state abbreviation is not enough either, since
# not every package writes one.
_ZIP_IN_ADDRESS = re.compile(r"\b(\d{5})(?:-\d{4})?\b(?!.*\b\d{5}\b)")


def county_from(prop: dict[str, Any]) -> str:
    """County, preferring the dedicated field and falling back to the address.

    `county` became a required field in schema 1.2. Packages extracted before
    that carry it only inside the address string, so it is parsed out rather
    than left empty — without it a cohort cannot be geographic.
    """
    stated = property_text(prop, "county")
    if stated:
        return stated
    match = _COUNTY_IN_ADDRESS.search(property_text(prop, "address"))
    return match.group(1).strip() if match else ""


def postal_code_from(prop: dict[str, Any]) -> str:
    """Five-digit ZIP, preferring the dedicated field and falling back to the address."""
    stated = property_text(prop, "postal_code")
    if stated:
        return stated[:5]
    match = _ZIP_IN_ADDRESS.search(property_text(prop, "address"))
    return match.group(1) if match else ""


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def check_pairing(evidence: dict[str, Any], analysis: dict[str, Any]) -> list[str]:
    """Confirm the two inputs describe the same extraction.

    Layer 2 finding fields point into Layer 1 by evidence id. Pairing an
    analysis with a re-extracted evidence file silently misresolves those
    pointers, so a mismatch is refused rather than reported as a warning.
    """
    source = analysis.get("source", {}) or {}
    problems: list[str] = []

    expected_records = source.get("evidence_record_count")
    actual_records = len(evidence.get("evidence_records", []) or [])
    if expected_records is not None and int(expected_records) != actual_records:
        problems.append(
            f"analysis was built from {expected_records} evidence records, "
            f"this evidence file has {actual_records}"
        )

    expected_generated = _text(source.get("extraction_generated_at"))
    actual_generated = _text((evidence.get("extraction_metadata", {}) or {}).get("generated_at"))
    if expected_generated and actual_generated and expected_generated != actual_generated:
        problems.append(
            f"analysis was built from an extraction generated at {expected_generated}, "
            f"this evidence file was generated at {actual_generated}"
        )

    return problems


def collect_section_metrics(
    evidence: dict[str, Any],
    analysis: dict[str, Any],
    property_type: str = "",
) -> list[dict[str, Any]]:
    """One metrics row per section in the Layer 2 taxonomy."""
    section_index = analysis.get("section_index", {}) or {}
    order: list[str] = list(section_index.get("order") or [])
    labels: dict[str, str] = dict(section_index.get("labels") or {})

    categories_by_key = {
        _text(item.get("key")): item for item in analysis.get("categories", []) or []
    }
    display = analysis.get("evidence_display", {}) or {}
    records_by_id = {
        _text(record.get("evidence_id")): record
        for record in evidence.get("evidence_records", []) or []
        if _text(record.get("evidence_id"))
    }

    # Group every input by the section Layer 2 assigned it to. Layer 3 never
    # reassigns a record: the section taxonomy belongs to Layer 2 and a second
    # mapping here would drift from the report the reader has in front of them.
    records_by_section: dict[str, list[dict[str, Any]]] = {key: [] for key in order}
    for evidence_id, view in display.items():
        section = _text(view.get("section"))
        record = records_by_id.get(_text(evidence_id))
        if record is None or section not in records_by_section:
            continue
        records_by_section[section].append(record)

    findings_by_section: dict[str, list[dict[str, Any]]] = {key: [] for key in order}
    for finding in analysis.get("findings", []) or []:
        section = _text(finding.get("primary_section"))
        if section in findings_by_section:
            findings_by_section[section].append(finding)

    questions_by_section: dict[str, list[dict[str, Any]]] = {key: [] for key in order}
    for item in analysis.get("open_questions", []) or []:
        section = _text(item.get("section"))
        if section in questions_by_section:
            questions_by_section[section].append(item)

    differences_by_section: dict[str, set[str]] = {key: set() for key in order}
    for item in analysis.get("cross_document_differences", []) or []:
        difference_id = _text(item.get("difference_id")) or _text(item.get("topic"))
        for section in item.get("sections", []) or []:
            key = _text(section)
            if key in differences_by_section:
                differences_by_section[key].add(difference_id)

    rows: list[dict[str, Any]] = []
    for section_key in order:
        category = categories_by_key.get(section_key)
        records = records_by_section.get(section_key, [])
        findings = findings_by_section.get(section_key, [])
        questions = questions_by_section.get(section_key, [])
        differences = differences_by_section.get(section_key, set())

        state, reason = section_applicability(section_key, category, len(records), records)

        professional = [item for item in records if is_professional_record(item)]
        seller = [item for item in records if is_seller_record(item)]
        limitations = [item for item in records if is_inspection_limitation_record(item)]

        tones = Counter(
            _text((display.get(_text(item.get("evidence_id"))) or {}).get("tone"))
            for item in records
        )
        repair_recommended = sum(
            1
            for item in records
            if (display.get(_text(item.get("evidence_id"))) or {}).get("repair_recommended")
        )

        condition_counts = {
            "significant_concern_findings": sum(
                1 for item in findings if _text(item.get("status")) == "significant_concern"
            ),
            "notable_findings": sum(
                1 for item in findings if _text(item.get("status")) == "notable"
            ),
            "issue_records": tones.get("concern", 0) + tones.get("mixed", 0),
            "attention_records": tones.get("attention", 0),
            "safety_findings": sum(1 for item in findings if item.get("safety_related")),
            "repair_recommended_records": repair_recommended,
        }

        disclosure_counts = {
            "open_questions": len(questions),
            "unresolved_findings": sum(
                1 for item in findings if _text(item.get("status")) == "unresolved"
            ),
            "source_differences": len(differences),
            "low_confidence_records": sum(1 for item in records if is_low_confidence_record(item)),
            "uncertain_records": sum(1 for item in records if is_uncertain_record(item)),
        }

        row: dict[str, Any] = {
            "section": section_key,
            "label": labels.get(section_key, section_key),
            "applicability": state,
            "applicability_reason": reason,
            # Layer 2's own words, carried through so the two reports agree.
            "layer2_status": _text((category or {}).get("status")) or None,
            "layer2_phrase": _text((category or {}).get("phrase")) or None,
            "layer2_evidence_strength": _text((category or {}).get("evidence_strength")) or None,
            "layer2_repair_signal": _text((category or {}).get("repair_cost_signal")) or None,
            "evidence_records": len(records),
            "professional_records": len(professional),
            "seller_records": len(seller),
            "inspection_limitation_records": len(limitations),
            "finding_count": len(findings),
        }

        # Which components a reader would expect this section to address, and
        # which of them a professional record actually did. Counting only the
        # limitations a report happens to state leaves a silent gap invisible.
        expected = expected_components(section_key)
        if expected:
            covered, not_covered = covered_components(section_key, records)
            source_key, source_label = expected_source(section_key, property_type)
            row["coverage"] = {
                "expected_count": len(expected),
                "covered_count": len(covered),
                "ratio": round(len(covered) / len(expected), 2),
                "covered": covered,
                "not_covered": not_covered,
                "expected_source": source_key,
                "expected_source_label": source_label,
            }
        else:
            row["coverage"] = None

        # A section that does not apply, or whose applicability the documents do
        # not establish, is reported without scores. Scoring it would turn an
        # absent feature into a deficiency.
        if state != APPLIES:
            row["condition"] = None
            row["disclosure"] = None
            # Coverage is computed above from the section key alone, which knows
            # nothing about applicability. Left in place it reads as a finding:
            # a property with no solar system would report that none of the five
            # solar components were examined, when there is no inverter and no
            # roof attachment to examine. A structural absence is not a coverage
            # gap, the same reason a property with no HOA is not penalised for
            # having no HOA documents.
            if row.get("coverage"):
                row["coverage"] = None
                row["coverage_omitted_reason"] = (
                    "This section does not apply, so there are no expected "
                    "components to examine and no coverage to report."
                )
            rows.append(row)
            continue

        if scores_condition(section_key):
            condition = build_condition_axis(condition_counts)
            # Layer 2's status caps the band. The score is untouched: an
            # unresolved section still reports whatever its deductions produce.
            slug, label, cap_reason = condition_band_for(
                condition["score"], row["layer2_status"]
            )
            condition["band"] = slug
            condition["band_label"] = label
            if cap_reason:
                condition["band_capped_by_layer2_status"] = row["layer2_status"]
                condition["band_cap_reason"] = cap_reason
            row["condition"] = condition
        else:
            row["condition"] = None
            row["condition_omitted_reason"] = (
                "This section describes records around the transaction, not the "
                "physical condition of the dwelling."
            )

        coverage_row = row.get("coverage") or {}
        disclosure = build_disclosure_axis(
            disclosure_counts,
            len(records),
            len(professional),
            len(limitations),
            coverage_ratio=coverage_row.get("ratio"),
            coverage_covered=coverage_row.get("covered_count"),
            coverage_expected=coverage_row.get("expected_count"),
        )
        slug, label = band_for(disclosure["score"], DISCLOSURE_BANDS)
        disclosure["band"] = slug
        disclosure["band_label"] = label
        row["disclosure"] = disclosure

        rows.append(row)

    return rows


def build_metrics(
    evidence: dict[str, Any],
    analysis: dict[str, Any],
) -> dict[str, Any]:
    """The complete Layer 3 metrics artifact for one property."""
    prop = evidence.get("property", {}) or {}
    property_type = property_text(prop, "property_type")
    sections = collect_section_metrics(evidence, analysis, property_type)

    scored_condition = [
        row["condition"]["score"] for row in sections if row.get("condition")
    ]
    scored_disclosure = [
        row["disclosure"]["score"] for row in sections if row.get("disclosure")
    ]

    def _mean(values: list[int]) -> int | None:
        return round(sum(values) / len(values)) if values else None

    # Property-level figures are the mean of the sections that were scored, per
    # axis. The two are never combined: a property can be well documented and
    # in poor condition, or the reverse, and one number cannot say which.
    property_summary = {
        "condition_score": _mean(scored_condition),
        "disclosure_score": _mean(scored_disclosure),
        "sections_total": len(sections),
        "sections_scored_condition": len(scored_condition),
        "sections_scored_disclosure": len(scored_disclosure),
        "sections_not_applicable": sum(
            1 for row in sections if row["applicability"] == NOT_APPLICABLE
        ),
        "sections_undetermined": sum(
            1 for row in sections if row["applicability"] == UNDETERMINED
        ),
        # Sections whose condition band Layer 2's status held below the score's
        # own band. The property-level band is left as the plain mean because the
        # condition labels now describe deductions rather than assert soundness,
        # and a mean of deductions is literally what the number is. This count is
        # what stops that top-line figure from hiding the flagged sections: a
        # reader seeing a high condition score with capped sections knows the
        # deductions landed on the disclosure axis instead.
        "sections_condition_band_capped": sum(
            1
            for row in sections
            if (row.get("condition") or {}).get("band_cap_reason")
        ),
    }
    for axis, bands in (("condition", CONDITION_BANDS), ("disclosure", DISCLOSURE_BANDS)):
        score = property_summary[f"{axis}_score"]
        if score is None:
            property_summary[f"{axis}_band"] = None
            property_summary[f"{axis}_band_label"] = None
        else:
            slug, label = band_for(score, bands)
            property_summary[f"{axis}_band"] = slug
            property_summary[f"{axis}_band_label"] = label

    # Cohort keys. A percentile is only meaningful among comparable properties: a
    # 2016 condominium and a 1950s detached house do not share a structure
    # baseline, and most of a condominium's envelope is association property that
    # never appears in a unit inspection. property_type is normalized because
    # Layer 1 records it as the source words it, and comparing on that free text
    # would give every property a cohort of one.
    #
    # property_key identifies a parcel across analyses. An APN is unique per
    # parcel and, with the ZIP, is readable: both are public record, so a hashed
    # key would add a secret to manage without concealing anything the county
    # does not already publish.
    postal_code = postal_code_from(prop)
    apn = property_text(prop, "apn")
    cohort = {
        "property_key": f"{postal_code}-{apn}" if postal_code and apn else None,
        "property_type": normalize_property_type(property_type) or None,
        "property_type_stated": property_type or None,
        "year_built": property_value(prop.get("year_built")),
        "county": county_from(prop) or None,
        "postal_code": postal_code or None,
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "property": {
            "address": property_text(prop, "address") or None,
            "apn": apn or None,
        },
        "cohort": cohort,
        "source": {
            "layer1_schema_version": _text(evidence.get("schema_version")) or None,
            "layer2_schema_version": _text(analysis.get("schema_version")) or None,
            "extraction_generated_at": _text(
                (evidence.get("extraction_metadata", {}) or {}).get("generated_at")
            ) or None,
            "analysis_generated_at": _text(analysis.get("generated_at")) or None,
            "evidence_record_count": len(evidence.get("evidence_records", []) or []),
            "document_count": len(evidence.get("documents", []) or []),
        },
        "property_summary": property_summary,
        # Continuous quantities the documents state outright, kept apart from the
        # two scored axes. Years are compared as years; converting them to a
        # 0-100 score would add our judgement to a figure already quantified.
        "key_factors": build_key_factors(
            evidence.get("evidence_records", []) or [], property_type
        ),
        "sections": sections,
        # Presentation values the renderer reads instead of deriving. Keeping the
        # bands and axis descriptions here means the HTML cannot label a score
        # differently from the artifact it came from.
        "axis_index": {
            "condition": {
                "label": "Recorded Condition",
                "question": "What do the documents record about the state of this section?",
                "bands": [
                    {"floor": floor, "band": slug, "label": label}
                    for floor, slug, label in CONDITION_BANDS
                ],
            },
            "disclosure": {
                "label": "Disclosure Completeness",
                "question": "How well documented is this section?",
                "bands": [
                    {"floor": floor, "band": slug, "label": label}
                    for floor, slug, label in DISCLOSURE_BANDS
                ],
            },
        },
    }


def run_self_test() -> int:
    """Verify the applicability and scoring rules on synthetic input."""
    failures = 0
    print("Layer 3 metrics self-test")
    print("=" * 60)

    # A conditional section with no evidence must not be scored as a gap.
    state, reason = section_applicability("hoa", None, 0)
    if state != UNDETERMINED:
        print(f"  FAIL  absent HOA scored as {state}, expected {UNDETERMINED}")
        failures += 1
    else:
        print(f"  ok    absent HOA is {state}, not a deduction")

    # Layer 2 calling a category N/A must be honoured.
    state, _ = section_applicability("solar", {"status": "not_applicable"}, 0)
    if state != NOT_APPLICABLE:
        print(f"  FAIL  Layer 2 N/A not honoured: got {state}")
        failures += 1
    else:
        print("  ok    Layer 2 not_applicable is honoured")

    # A universal section with no evidence is a documentation gap.
    state, _ = section_applicability("roof_attic", None, 0)
    if state != APPLIES:
        print(f"  FAIL  undocumented roof scored as {state}, expected {APPLIES}")
        failures += 1
    else:
        print("  ok    undocumented roof still applies (a gap, not an absence)")

    # An unexamined section must not score well on disclosure just because
    # nothing adverse was written down.
    clean = build_condition_axis({})
    unexamined = build_disclosure_axis({}, evidence_count=0, professional_count=0)
    if clean["score"] != 100:
        print(f"  FAIL  a section with nothing recorded scored {clean['score']} on condition")
        failures += 1
    elif unexamined["score"] >= 85:
        print(f"  FAIL  an unexamined section scored {unexamined['score']} on disclosure")
        failures += 1
    else:
        print(
            f"  ok    nothing recorded: condition {clean['score']}, "
            f"disclosure {unexamined['score']} (the axes disagree, as intended)"
        )

    # Seller-only documentation is thin however many answers it contains.
    seller_only = build_disclosure_axis({}, evidence_count=12, professional_count=0)
    inspected = build_disclosure_axis({}, evidence_count=12, professional_count=4)
    if seller_only["score"] >= inspected["score"]:
        print("  FAIL  seller-only documentation scored as well as an inspected section")
        failures += 1
    else:
        print(
            f"  ok    seller-only {seller_only['score']} < inspected "
            f"{inspected['score']} on disclosure"
        )

    # Deductions are capped, so a thoroughly documented section cannot bottom out.
    many = build_condition_axis({"attention_records": 40})
    if many["score"] <= 0:
        print("  FAIL  deduction cap did not hold; score bottomed out at 0")
        failures += 1
    elif not any(item["capped"] for item in many["deductions"]):
        print("  FAIL  a capped deduction was not marked as capped")
        failures += 1
    else:
        print(f"  ok    40 notes cap out at score {many['score']}, marked capped")

    # Every lost point must be attributable.
    audited = build_condition_axis({"significant_concern_findings": 1, "notable_findings": 2})
    if audited["score"] + sum(d["points"] for d in audited["deductions"]) != 100:
        print("  FAIL  deductions do not account for the score")
        failures += 1
    else:
        print(f"  ok    score {audited['score']} fully attributable to its deductions")

    # An unresolved section routes its deductions to the disclosure axis, which
    # leaves the condition score untouched. The band must not then report the
    # section as undeducted, or the report contradicts Layer 2.
    slug_u, label_u, reason_u = condition_band_for(100, "unresolved")
    if slug_u == "clear" or reason_u is None:
        print("  FAIL  an unresolved section reached the top condition band")
        failures += 1
    else:
        print(f"  ok    unresolved at score 100 is held at '{slug_u}' with a reason")

    # The cap moves the band only. Capping the score would fold disclosure
    # evidence into the condition axis, which is the synthesis this design bans.
    plain = build_condition_axis({})
    if plain["score"] != 100 or plain["deductions"]:
        print("  FAIL  an undeducted condition axis did not score 100")
        failures += 1
    else:
        print("  ok    the band cap leaves the score and deductions untouched")

    # Reverse test: a status with no ceiling must pass through unchanged, and a
    # score already below the ceiling must not be promoted up to it.
    slug_n, _, reason_n = condition_band_for(100, "neutral_context")
    slug_low, _, reason_low = condition_band_for(10, "unresolved")
    if slug_n != "clear" or reason_n is not None:
        print("  FAIL  a neutral section was capped without cause")
        failures += 1
    elif slug_low != "significant" or reason_low is not None:
        print("  FAIL  the ceiling promoted a low score instead of capping a high one")
        failures += 1
    else:
        print("  ok    uncapped statuses pass through; the ceiling never promotes")

    # The condition labels must not assert an absence this axis never
    # established. "Nothing adverse recorded" was exactly that claim.
    asserting = [
        label for _, _, label in CONDITION_BANDS
        if "nothing" in label.lower() or "adverse" in label.lower()
    ]
    if asserting:
        print(f"  FAIL  a condition band asserts an absence: {asserting}")
        failures += 1
    else:
        print("  ok    condition bands describe deductions, not soundness")

    # A records-only section carries no condition axis.
    if scores_condition("title_liens_taxes"):
        print("  FAIL  a title section was given a condition score")
        failures += 1
    else:
        print("  ok    records-only sections carry no condition score")

    # An owner-facing restriction is not an inspection limit. Only the party
    # performing an inspection can declare its scope, so a professional
    # statement type is required and HOA or title wording must not match.
    owner_restrictions = [
        {"statement_type": "hoa_record", "subcategory": "pet_restrictions"},
        {"statement_type": "hoa_record", "subcategory": "rental_restrictions"},
        {"statement_type": "hoa_record", "subcategory": "parking_and_garage_restrictions"},
        {"statement_type": "title_record", "subcategory": "affordable_housing_restriction"},
        {"statement_type": "seller_report", "subcategory": "deed_restrictions"},
    ]
    misread = [
        item["subcategory"]
        for item in owner_restrictions
        if is_inspection_limitation_record(item)
    ]
    if misread:
        print(f"  FAIL  owner restrictions read as inspection limits: {misread}")
        failures += 1
    else:
        print("  ok    owner restrictions are not counted as inspection limits")

    real_limits = [
        {"statement_type": "inspector_observation", "subcategory": "roof_inspection_limitation"},
        {"statement_type": "inspector_observation", "subcategory": "cooling_inspection_limitation"},
        {"statement_type": "specialist_observation", "subcategory": "inspection_limitations"},
        {"statement_type": "specialist_observation", "subcategory": "wdo_roof_scope_exclusion"},
        {"statement_type": "specialist_observation", "subcategory": "lead_paint_testing_scope"},
    ]
    unmatched = [
        item["subcategory"]
        for item in real_limits
        if not is_inspection_limitation_record(item)
    ]
    if unmatched:
        print(f"  FAIL  professional inspection limits not detected: {unmatched}")
        failures += 1
    else:
        print(f"  ok    all {len(real_limits)} professional inspection limits detected")

    # A section written about but never examined must not outscore one that was
    # examined, and must be stated as such rather than left to a number.
    examined = build_disclosure_axis({}, evidence_count=6, professional_count=4, limitation_count=0)
    partial = build_disclosure_axis({}, evidence_count=6, professional_count=4, limitation_count=2)
    written_only = build_disclosure_axis({}, evidence_count=6, professional_count=2, limitation_count=2)
    ordered = examined["score"] > partial["score"] > written_only["score"]
    states = (
        examined["examination"],
        partial["examination"],
        written_only["examination"],
    )
    if not ordered:
        print(
            f"  FAIL  examination coverage not ordered: examined {examined['score']}, "
            f"partial {partial['score']}, written-only {written_only['score']}"
        )
        failures += 1
    elif states != ("examined", "partially_examined", "documented_only"):
        print(f"  FAIL  examination states wrong: {states}")
        failures += 1
    else:
        print(
            f"  ok    examined {examined['score']} > partly examined {partial['score']} "
            f"> written about only {written_only['score']}"
        )

    # A section with no professional record at all is still the worst case, and
    # a written-about-only section is no better than that.
    none_at_all = build_disclosure_axis({}, evidence_count=6, professional_count=0, limitation_count=0)
    if written_only["score"] > none_at_all["score"]:
        print(
            f"  FAIL  written-about-only {written_only['score']} outscored "
            f"no professional record {none_at_all['score']}"
        )
        failures += 1
    else:
        print("  ok    written about only scores no better than never examined")

    # A key factor is a continuous quantity, compared as the source states it.
    # Both the weighted average and the shortest component are reported: two
    # properties can share an average while one has a component due far sooner.
    roof_components = [
        {"name": "Flat Roofs", "useful_life_years": 20, "remaining_years": 10, "replacement_cost": 793000},
        {"name": "Comp Shingle Roof", "useful_life_years": 25, "remaining_years": 15, "replacement_cost": 555000},
        {"name": "Metal Roofs", "useful_life_years": 40, "remaining_years": 30, "replacement_cost": 93350},
    ]
    life = summarize_remaining_life(roof_components)
    expected_weighted = round(
        (10 * 793000 + 15 * 555000 + 30 * 93350) / (793000 + 555000 + 93350), 1
    )
    if life["weighted_average_years"] != expected_weighted:
        print(f"  FAIL  weighted life {life['weighted_average_years']}, expected {expected_weighted}")
        failures += 1
    elif life["shortest_component_years"] != 10:
        print(f"  FAIL  shortest component {life['shortest_component_years']}, expected 10")
        failures += 1
    else:
        print(
            f"  ok    roof life weighted {life['weighted_average_years']}y, "
            f"shortest {life['shortest_component_years']}y, both reported"
        )

    # An unweighted mean would let a trash-enclosure roof count as much as the
    # main roof plane, so the weighting must actually change the result.
    unweighted = sum(item["remaining_years"] for item in roof_components) / len(roof_components)
    if abs(life["weighted_average_years"] - unweighted) < 0.5:
        print(f"  FAIL  weighting had no effect: {life['weighted_average_years']} vs {unweighted}")
        failures += 1
    else:
        print(f"  ok    cost weighting changes the result ({unweighted:.1f}y unweighted)")

    # An enclosure carries a roof but is not the dwelling's roof.
    if is_roof_component("Trash Enclosure Roof"):
        print("  FAIL  a trash enclosure roof was counted as the dwelling roof")
        failures += 1
    elif not is_roof_component("Comp Shingle Roof"):
        print("  FAIL  a shingle roof was not recognised as a roof component")
        failures += 1
    else:
        print("  ok    enclosure roofs excluded, dwelling roofs included")

    # An absent factor is null, never zero: a detached house has no reserve study.
    absent = build_key_factors([], "Single Family Residence")
    roof_absent = absent["roof_remaining_life"]
    if roof_absent["weighted_average_years"] is not None:
        print(f"  FAIL  missing roof life became {roof_absent['weighted_average_years']!r}")
        failures += 1
    elif absent["property_type_key"] != "single_family":
        print(f"  FAIL  property type key wrong: {absent['property_type_key']!r}")
        failures += 1
    else:
        print("  ok    an unavailable factor is null, not zero")

    # A free-text property type must reduce to a comparison key, or every
    # property forms a cohort of one and no percentile is ever possible.
    type_cases = [
        ("Condominium (townhouse-style), Unit No. 18 in Building 604", "condominium"),
        ("Single Family Residence", "single_family"),
        ("Townhome", "townhouse"),
        ("Detached SFR", "single_family"),
    ]
    wrong = [
        (raw, normalize_property_type(raw))
        for raw, want in type_cases
        if normalize_property_type(raw) != want
    ]
    if wrong:
        print(f"  FAIL  property type not normalized: {wrong}")
        failures += 1
    else:
        print(f"  ok    all {len(type_cases)} property types reduce to a cohort key")

    # Expected coverage must be more granular than the section taxonomy, or it
    # cannot see inside a section, and every component needs match terms.
    sections_with_coverage = [key for key in EXPECTED_COVERAGE]
    thin = [key for key in sections_with_coverage if len(EXPECTED_COVERAGE[key]) < 4]
    untermed = [
        component
        for key in sections_with_coverage
        for component in EXPECTED_COVERAGE[key]
        if not COMPONENT_TERMS.get(component)
    ]
    if thin:
        print(f"  FAIL  sections with fewer than 4 expected components: {thin}")
        failures += 1
    elif untermed:
        print(f"  FAIL  expected components with no match terms: {untermed[:5]}")
        failures += 1
    else:
        total = sum(len(EXPECTED_COVERAGE[key]) for key in sections_with_coverage)
        print(
            f"  ok    {total} expected components across {len(sections_with_coverage)} "
            "sections, all with match terms"
        )

    # Coverage must affect the score, or the expected-component list is decoration.
    full = build_disclosure_axis({}, 6, 4, 0, coverage_ratio=1.0, coverage_covered=6, coverage_expected=6)
    most = build_disclosure_axis({}, 6, 4, 0, coverage_ratio=0.67, coverage_covered=4, coverage_expected=6)
    half = build_disclosure_axis({}, 6, 4, 0, coverage_ratio=0.33, coverage_covered=2, coverage_expected=6)
    zero = build_disclosure_axis({}, 6, 4, 0, coverage_ratio=0.0, coverage_covered=0, coverage_expected=6)
    if not (full["score"] > most["score"] > half["score"] > zero["score"]):
        print(
            f"  FAIL  coverage not monotonic: 6/6={full['score']} 4/6={most['score']} "
            f"2/6={half['score']} 0/6={zero['score']}"
        )
        failures += 1
    else:
        print(
            f"  ok    coverage moves the score: 6/6={full['score']} 4/6={most['score']} "
            f"2/6={half['score']} 0/6={zero['score']}"
        )

    # A section covering nothing is no better documented than one with no
    # professional record at all.
    no_pro = build_disclosure_axis({}, 6, 0, 0)
    if zero["score"] > no_pro["score"]:
        print(f"  FAIL  zero coverage {zero['score']} outscored no professional {no_pro['score']}")
        failures += 1
    else:
        print("  ok    zero coverage scores no better than no professional record")

    # A section with no expected-component list must not be deducted for coverage.
    unlisted = build_disclosure_axis({}, 6, 4, 0, coverage_ratio=None)
    if any(d["metric"] == "expected_components_not_examined" for d in unlisted["deductions"]):
        print("  FAIL  a section with no expected list was deducted for coverage")
        failures += 1
    else:
        print("  ok    sections with no expected list carry no coverage deduction")

    # A form that asks whether a feature exists, answered no, makes the section
    # not applicable: there is nothing to examine and a coverage deduction would
    # penalise the package for a feature the property does not have.
    solar_absent = [{
        "evidence_id": "EV-191",
        "claim_response": "no",
        "subcategory": "solar_system_existence",
        "normalized_fact": "The seller answered No to awareness of the existence of a solar power system.",
    }]
    state, reason = section_applicability("solar", None, len(solar_absent), solar_absent)
    if state != NOT_APPLICABLE:
        print(f"  FAIL  a form-stated absent solar system scored as {state}")
        failures += 1
    elif "not a professional confirmation" not in reason:
        print("  FAIL  the reason does not qualify the form answer")
        failures += 1
    else:
        print("  ok    a form-stated absent feature is not applicable, with the caveat recorded")

    # An inapplicable section must not report a coverage gap. The coverage block
    # is built from the section key before applicability is known, so the branch
    # that drops the scores has to drop coverage too: "0 of 5 solar components
    # examined" on a property with no solar system states a gap that cannot
    # exist. Exercised end to end, because the ordering of those two steps is
    # exactly what regressed.
    absent_sections = collect_section_metrics(
        {
            "evidence_records": [{
                "evidence_id": "EV-191",
                "category": "solar",
                "subcategory": "solar_system_existence",
                "claim_response": "no",
                "statement_type": "seller_report",
                "normalized_fact": (
                    "The seller answered No to awareness of the existence of a "
                    "solar power system."
                ),
            }],
        },
        {
            "section_index": {"order": ["solar"], "labels": {"solar": "Solar"}},
            "categories": [{"key": "solar", "status": "neutral_context"}],
            "evidence_display": {"EV-191": {"section": "solar", "tone": "neutral"}},
        },
        property_type="single_family",
    )
    absent = absent_sections[0]
    if absent["applicability"] != NOT_APPLICABLE:
        print(f"  FAIL  the absent-solar fixture came back as {absent['applicability']}")
        failures += 1
    elif absent.get("coverage") is not None:
        print(
            "  FAIL  an inapplicable section still reports coverage "
            f"{absent['coverage'].get('covered_count')}/{absent['coverage'].get('expected_count')}"
        )
        failures += 1
    elif not absent.get("coverage_omitted_reason"):
        print("  FAIL  coverage was dropped without recording why")
        failures += 1
    else:
        print("  ok    an inapplicable section reports no coverage gap, and says why")

    # Reverse test: the same section on a property that does have the feature
    # must keep its coverage, or the fix above would silence real gaps.
    present_sections = collect_section_metrics(
        {
            "evidence_records": [{
                "evidence_id": "EV-011",
                "category": "solar",
                "subcategory": "ownership_status",
                "claim_response": "yes",
                "statement_type": "seller_report",
                "normalized_fact": "Seller reported the existence of a solar power system",
            }],
        },
        {
            "section_index": {"order": ["solar"], "labels": {"solar": "Solar"}},
            "categories": [{"key": "solar", "status": "neutral_context"}],
            "evidence_display": {"EV-011": {"section": "solar", "tone": "neutral"}},
        },
        property_type="single_family",
    )
    present = present_sections[0]
    if present["applicability"] != APPLIES:
        print(f"  FAIL  a stated-present feature came back as {present['applicability']}")
        failures += 1
    elif not present.get("coverage"):
        print("  FAIL  an applicable section lost its coverage block")
        failures += 1
    else:
        print(
            "  ok    an applicable section keeps coverage "
            f"({present['coverage']['covered_count']}/{present['coverage']['expected_count']})"
        )

    # But a record whose subcategory merely contains "exists" must not be read as
    # the subject being absent. This one turned a property with a monthly
    # assessment and forty-five HOA records into a property with no HOA.
    hoa_defects = [{
        "evidence_id": "EV-045",
        "claim_response": "no",
        "subcategory": "common_area_defect_notices",
        "normalized_fact": "HOA demand answers No to whether a preliminary list of defects exists.",
    }]
    state, _ = section_applicability("hoa", None, len(hoa_defects), hoa_defects)
    if state != APPLIES:
        print(f"  FAIL  'no list of defects exists' read as no HOA: got {state}")
        failures += 1
    else:
        print("  ok    a defect-notice answer does not make the HOA section inapplicable")

    # A condition problem with a feature is not the feature being absent.
    heater_leak = [{
        "evidence_id": "EV-900",
        "claim_response": "no",
        "subcategory": "water_heater_condition",
        "normalized_fact": "No awareness of a leak at the water heater.",
    }]
    state, _ = section_applicability("water_heater", None, len(heater_leak), heater_leak)
    if state != APPLIES:
        print(f"  FAIL  a water heater condition answer read as no water heater: {state}")
        failures += 1
    else:
        print("  ok    a condition answer does not make its section inapplicable")

    # A sub-feature reported absent does not make its whole section inapplicable
    # when another record in the same section reports the subject present. An
    # inspector recording "cooling system: none" answers for the cooling half of
    # HVAC, not for the furnace the same report describes and examines. Reading
    # the first reported_absent record as decisive discarded a section holding ten
    # professional records and contradicted the Layer 2 status for that category.
    hvac_mixed = [
        {
            "evidence_id": "EV-088",
            "subject_existence": "reported_absent",
            "subcategory": "cooling_equipment",
            "normalized_fact": "No permanently installed cooling system is present.",
        },
        {
            "evidence_id": "EV-086",
            "subject_existence": "reported_present",
            "subcategory": "heating_equipment",
            "normalized_fact": "Gas forced-air furnace, operational at the time of inspection.",
        },
    ]
    state, _ = section_applicability("hvac", None, len(hvac_mixed), hvac_mixed)
    if state != APPLIES:
        print(f"  FAIL  absent cooling read as absent HVAC despite a present furnace: {state}")
        failures += 1
    else:
        print("  ok    an absent sub-feature does not void a section that reports one present")

    # The same section with nothing reported present stays inapplicable, so the
    # guard above narrows the rule rather than disabling it.
    solar_absent = [{
        "evidence_id": "EV-144",
        "subject_existence": "reported_absent",
        "subcategory": "solar_system_existence",
        "normalized_fact": "Seller answered No to the existence of a solar power system.",
    }]
    state, _ = section_applicability("solar", None, len(solar_absent), solar_absent)
    if state != NOT_APPLICABLE:
        print(f"  FAIL  a solely reported-absent section should stay not_applicable: {state}")
        failures += 1
    else:
        print("  ok    a section reported absent with no present record stays not applicable")

    # A Layer 1 property field may be a bare scalar or a list of
    # {value, sources, notes} entries. Both forms occur, and reading the wrapped
    # form with str() made the whole JSON structure the cohort key.
    wrapped = {
        "apn": [{"value": "501-108-36", "sources": [{"document_id": "DOC-018"}], "notes": "none"}],
        "year_built": [{"value": 1955, "sources": [], "notes": "Effective year 1956."}],
        "property_type": [{"value": "Single Family Residential", "sources": [], "notes": "none"}],
        "address": [{"value": "36122 Example Dr, Fremont, CA 94536", "sources": [], "notes": "none"}],
    }
    bare = {
        "apn": "205-58-037",
        "year_built": 2016,
        "property_type": "Condominium (townhouse-style)",
        "address": "351 Example Ter, Sunnyvale, CA 94085-4530, Santa Clara County",
    }
    checks = [
        ("wrapped apn", property_text(wrapped, "apn"), "501-108-36"),
        ("bare apn", property_text(bare, "apn"), "205-58-037"),
        ("wrapped year", property_value(wrapped.get("year_built")), 1955),
        ("bare year", property_value(bare.get("year_built")), 2016),
        ("wrapped type", normalize_property_type(property_text(wrapped, "property_type")), "single_family"),
        ("bare type", normalize_property_type(property_text(bare, "property_type")), "condominium"),
    ]
    wrong = [(label, got, want) for label, got, want in checks if got != want]
    if wrong:
        print(f"  FAIL  property field unwrapping: {wrong}")
        failures += 1
    else:
        print(f"  ok    all {len(checks)} property fields unwrap in both forms")

    # ZIP and county fall back to the address for packages predating schema 1.2.
    fallbacks = [
        ("zip from wrapped address", postal_code_from(wrapped), "94536"),
        ("zip from bare address", postal_code_from(bare), "94085"),
        ("county from address", county_from(bare), "Santa Clara"),
        ("county absent", county_from(wrapped), ""),
        ("stated county wins", county_from({"county": "Alameda", "address": bare["address"]}), "Alameda"),
    ]
    wrong = [(label, got, want) for label, got, want in fallbacks if got != want]
    if wrong:
        print(f"  FAIL  cohort key fallback: {wrong}")
        failures += 1
    else:
        print(f"  ok    all {len(fallbacks)} cohort keys resolve, stated field taking precedence")

    print()
    print("SELF-TEST FAILED" if failures else "SELF-TEST PASSED")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Extract Layer 3 per-section metrics from Layer 1 and Layer 2 output.",
    )
    parser.add_argument("evidence_path", nargs="?", help="Path to property_evidence.json")
    parser.add_argument(
        "analysis_path",
        nargs="?",
        help="Path to property_analysis.json (defaults to beside the evidence file)",
    )
    parser.add_argument("--out", help="Output path (defaults to property_metrics.json beside the input)")
    parser.add_argument("--self-test", action="store_true", help="Run the built-in guard checks")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test()

    if not args.evidence_path:
        parser.error("evidence_path is required unless --self-test is given")

    evidence_path = Path(args.evidence_path)
    if not evidence_path.is_file():
        print(f"error: no such file: {evidence_path}", file=sys.stderr)
        return 1

    analysis_path = (
        Path(args.analysis_path)
        if args.analysis_path
        else evidence_path.with_name("property_analysis.json")
    )
    if not analysis_path.is_file():
        print(
            f"error: no Layer 2 analysis at {analysis_path}\n"
            "Run hatch-home-property-analysis with --emit-analysis first.",
            file=sys.stderr,
        )
        return 1

    evidence = load_json(evidence_path)
    analysis = load_json(analysis_path)

    problems = check_pairing(evidence, analysis)
    if problems:
        print("error: the analysis and evidence files describe different extractions:", file=sys.stderr)
        for item in problems:
            print(f"  - {item}", file=sys.stderr)
        print("Re-run Layer 2 against this evidence file before extracting metrics.", file=sys.stderr)
        return 1

    metrics = build_metrics(evidence, analysis)
    out_path = Path(args.out) if args.out else evidence_path.with_name("property_metrics.json")
    out_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")

    summary = metrics["property_summary"]
    print(
        f"  Recorded condition:      {summary['condition_score']} "
        f"({summary['condition_band_label']}) over {summary['sections_scored_condition']} sections"
    )
    print(
        f"  Disclosure completeness: {summary['disclosure_score']} "
        f"({summary['disclosure_band_label']}) over {summary['sections_scored_disclosure']} sections"
    )
    print(
        f"  Not scored: {summary['sections_not_applicable']} not applicable, "
        f"{summary['sections_undetermined']} undetermined"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
