#!/usr/bin/env python3
"""Validate the Hatch Home Layer 2 analysis derived from property_evidence.json.

Enforces the Layer 2 invariants: findings must be source-traceable, counts must
be finding counts rather than evidence-record counts, statuses must not be
misassigned, amount kinds must stay distinct, and no generated text may contain
buyer-action or recommendation language.

Usage:
    python3 validate_analysis.py /path/to/property_evidence.json
    python3 validate_analysis.py /path/to/property_evidence.json --html report.html
    python3 validate_analysis.py --self-test
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from analysis_model import (  # noqa: E402
    ALL_REPAIR_SIGNALS,
    ALL_STATUSES,
    ALL_STRENGTHS,
    SIGNAL_NOT_APPLICABLE,
    STATUS_FAVORABLE,
    STATUS_NEUTRAL,
    STATUS_NOTABLE,
    STATUS_NOT_APPLICABLE,
    STATUS_SIGNIFICANT,
    STATUS_UNRESOLVED,
    amount_kind,
    amount_value,
    build_analysis,
    concern_tier,
    is_itemized_amount,
    is_material_concern_record,
    is_neutral_existence_record,
    is_seller_no_awareness,
)

# --------------------------------------------------------------------------
# Buyer-action / recommendation language that Layer 2 must never produce.
# Layer 3 owns all of these.
# --------------------------------------------------------------------------

ACTION_PATTERNS: list[tuple[str, str]] = [
    (r"\bbuyer should\b", "buyer directive"),
    (r"\byou should\b", "reader directive"),
    (r"\bwe recommend\b", "recommendation"),
    (r"\brecommend(?:s|ed)? (?:getting|obtaining|requesting|hiring|retaining)\b", "recommendation"),
    (r"\bask (?:the )?seller\b", "seller request"),
    (r"\brequest (?:the |a |current |updated )?(?:seller|clearance|payoff|credit|documentation|confirmation)\b", "request directive"),
    (r"\bobtain (?:a |an |the )?(?:clearance|payoff|estimate|inspection|quote)\b", "obtain directive"),
    (r"\bnegotiat(?:e|ing|ion)\b", "negotiation strategy"),
    (r"\bconsider (?:a )?credit\b", "credit suggestion"),
    (r"\bconsult (?:a|an|with)\b", "referral"),
    (r"\bbefore closing\b", "closing condition"),
    (r"\bbefore removing (?:the )?contingency\b", "contingency strategy"),
    (r"\bcontingency (?:strategy|recommendation)\b", "contingency strategy"),
    (r"\bdeal[- ]breaker\b", "verdict"),
    (r"\b(?:do not|don't) buy\b", "verdict"),
    (r"\bwalk away\b", "verdict"),
    (r"\boffer (?:adjustment|price reduction)\b", "offer strategy"),
    (r"\bred flag\b", "risk verdict"),
    (r"\bmust be repaired\b", "directive"),
    (r"\bshould be (?:repaired|replaced|inspected|reviewed)\b", "directive"),
]

# Phrases that legitimately appear in evidence text quoted from source
# documents. A source's own recommendation is Layer 1 data, not Layer 2 advice.
SOURCE_FIELD_KEYS = {"raw_source_text", "recommendation", "notes", "normalized_fact"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.passed: list[str] = []

    def error(self, check: str, detail: str) -> None:
        self.errors.append(f"[{check}] {detail}")

    def warn(self, check: str, detail: str) -> None:
        self.warnings.append(f"[{check}] {detail}")

    def ok(self, check: str, detail: str = "") -> None:
        self.passed.append(f"[{check}] {detail}" if detail else f"[{check}]")

    @property
    def failed(self) -> bool:
        return bool(self.errors)


# --------------------------------------------------------------------------
# Individual checks
# --------------------------------------------------------------------------

def check_referential_integrity(analysis: dict[str, Any], data: dict[str, Any], report: Report) -> None:
    """Finding evidence, repair, and amount IDs must exist in Layer 1.

    Also checks Layer 1's own cross-references, because the analysis model
    silently drops IDs it cannot resolve — a dangling reference would
    otherwise never surface.
    """
    evidence_ids = {str(r.get("evidence_id")) for r in data.get("evidence_records", []) or [] if r.get("evidence_id")}
    repair_ids = {str(r.get("repair_id")) for r in data.get("repair_events", []) or [] if r.get("repair_id")}
    amount_ids = {str(a.get("amount_id")) for a in data.get("quoted_amounts", []) or [] if a.get("amount_id")}
    difference_ids = {str(d.get("difference_id")) for d in data.get("source_differences", []) or [] if d.get("difference_id")}
    missing_ids = {str(m.get("missing_id")) for m in data.get("missing_information", []) or [] if m.get("missing_id")}

    bad = 0
    for finding in analysis["findings"]:
        fid = finding["finding_id"]
        for ref in finding["evidence_ids"]:
            if ref not in evidence_ids:
                report.error("evidence-id-exists", f"{fid} references unknown evidence {ref}")
                bad += 1
        for ref in finding["repair_event_ids"]:
            if ref not in repair_ids:
                report.error("repair-id-exists", f"{fid} references unknown repair event {ref}")
                bad += 1
        for ref in finding["amount_ids"]:
            if ref not in amount_ids:
                report.error("amount-id-exists", f"{fid} references unknown amount {ref}")
                bad += 1
        for ref in finding["difference_ids"]:
            if ref not in difference_ids:
                report.error("difference-id-exists", f"{fid} references unknown difference {ref}")
                bad += 1
        for ref in finding["missing_ids"]:
            if ref not in missing_ids:
                report.error("missing-id-exists", f"{fid} references unknown missing item {ref}")
                bad += 1

    def refs(item: dict[str, Any], key: str) -> list[str]:
        value = item.get(key, [])
        if isinstance(value, str):
            value = [value]
        return [str(v).strip() for v in value or [] if str(v).strip() and str(v).strip().lower() != "none"]

    # Layer 1 cross-references the analysis silently ignores.
    for event in data.get("repair_events", []) or []:
        rid = event.get("repair_id")
        for ref in refs(event, "related_evidence_ids"):
            if ref not in evidence_ids:
                report.error("layer1-xref", f"repair {rid} references unknown evidence {ref}")
                bad += 1
        for ref in refs(event, "related_amount_ids"):
            if ref not in amount_ids:
                report.error("layer1-xref", f"repair {rid} references unknown amount {ref}")
                bad += 1
    for diff in data.get("source_differences", []) or []:
        for ref in refs(diff, "evidence_ids"):
            if ref not in evidence_ids:
                report.error("layer1-xref", f"difference {diff.get('difference_id')} references unknown evidence {ref}")
                bad += 1
    for miss in data.get("missing_information", []) or []:
        for ref in refs(miss, "referenced_by"):
            if ref.upper().startswith("EV-") and ref not in evidence_ids:
                report.error("layer1-xref", f"missing item {miss.get('missing_id')} references unknown evidence {ref}")
                bad += 1
    for rel in data.get("evidence_relationships", []) or []:
        if not isinstance(rel, dict):
            continue
        candidates: list[str] = []
        for key in ("evidence_ids", "from_evidence_id", "to_evidence_id", "source_evidence_id", "target_evidence_id"):
            candidates.extend(refs(rel, key))
        for ref in candidates:
            if ref not in evidence_ids:
                report.error("layer1-xref", f"evidence relationship references unknown evidence {ref}")
                bad += 1
    for comp in data.get("system_components", []) or []:
        for ref in refs(comp, "related_evidence_ids"):
            if ref not in evidence_ids:
                report.error("layer1-xref", f"component {comp.get('component')} references unknown evidence {ref}")
                bad += 1

    if not bad:
        report.ok("referential-integrity", f"all IDs in {len(analysis['findings'])} findings and Layer 1 cross-references resolve")


def check_findings_have_evidence(analysis: dict[str, Any], report: Report) -> None:
    """Every finding, especially Key Findings, must cite supporting evidence."""
    key_ids = set(analysis.get("key_finding_ids", []))
    empty = [f["finding_id"] for f in analysis["findings"] if not f["evidence_ids"]]
    if empty:
        report.error("finding-has-evidence", f"findings with no evidence: {', '.join(empty)}")
    else:
        report.ok("finding-has-evidence", "every finding cites at least one evidence record")

    key_empty = [f["finding_id"] for f in analysis["findings"] if f["finding_id"] in key_ids and not f["evidence_ids"]]
    if key_empty:
        report.error("key-finding-has-evidence", f"key findings with no evidence: {', '.join(key_empty)}")
    elif key_ids:
        report.ok("key-finding-has-evidence", f"{len(key_ids)} key findings all source-traceable")


def check_no_evidence_count_as_findings(analysis: dict[str, Any], report: Report) -> None:
    """Category finding_count must count findings, not evidence records."""
    bad = []
    for cat in analysis["categories"]:
        expected = len(cat["finding_ids"])
        if cat["finding_count"] != expected:
            bad.append(f"{cat['label']}: finding_count={cat['finding_count']} but {expected} finding_ids")
        # A finding count equal to a larger evidence count is the classic bug.
        if cat["finding_count"] and cat["finding_count"] == cat["supporting_evidence_count"] and cat["supporting_evidence_count"] > 3:
            report.warn(
                "finding-count-semantics",
                f"{cat['label']}: finding_count equals supporting_evidence_count ({cat['finding_count']}) — verify clustering",
            )
    if bad:
        for item in bad:
            report.error("finding-count-semantics", item)
    else:
        report.ok("finding-count-semantics", "category counts are finding counts, not evidence-record counts")

    total_findings = analysis["counts"]["findings"]
    total_evidence = analysis["counts"]["evidence_records"]
    if total_evidence and total_findings > total_evidence:
        report.error("finding-count-semantics", f"{total_findings} findings exceed {total_evidence} evidence records")


def check_not_applicable_not_favorable(analysis: dict[str, Any], report: Report) -> None:
    """not_applicable must never be presented as favorable/green."""
    bad = []
    for cat in analysis["categories"]:
        if cat["status"] != STATUS_NOT_APPLICABLE:
            continue
        if cat["finding_count"] or cat["finding_ids"]:
            bad.append(f"{cat['label']}: not_applicable but has {cat['finding_count']} findings")
        phrase = (cat.get("phrase") or "").lower()
        if "favorable" in phrase or "no issue" in phrase or "looks okay" in phrase:
            bad.append(f"{cat['label']}: not_applicable phrase reads as favorable ({cat['phrase']!r})")
        if cat.get("repair_cost_signal") != SIGNAL_NOT_APPLICABLE:
            bad.append(f"{cat['label']}: not_applicable but repair signal is {cat['repair_cost_signal']}")
    if bad:
        for item in bad:
            report.error("na-not-favorable", item)
    else:
        na = [c["label"] for c in analysis["categories"] if c["status"] == STATUS_NOT_APPLICABLE]
        report.ok("na-not-favorable", f"{len(na)} N/A categories not presented as favorable")


def check_seller_no_awareness_not_favorable(analysis: dict[str, Any], data: dict[str, Any], report: Report) -> None:
    """Seller lack of awareness alone must not create a favorable finding."""
    records_by_id = {str(r.get("evidence_id")): r for r in data.get("evidence_records", []) or []}
    bad = []
    for finding in analysis["findings"]:
        if finding["status"] != STATUS_FAVORABLE:
            continue
        linked = [records_by_id[e] for e in finding["evidence_ids"] if e in records_by_id]
        if linked and all(is_seller_no_awareness(r) for r in linked):
            bad.append(f"{finding['finding_id']} ({finding['title'][:50]})")
    if bad:
        for item in bad:
            report.error("seller-no-awareness", f"favorable finding backed only by seller no-awareness: {item}")
    else:
        report.ok("seller-no-awareness", "no favorable finding rests solely on seller lack of awareness")

    # Also verify the record-level predicate directly.
    leaked = [
        str(r.get("evidence_id"))
        for r in data.get("evidence_records", []) or []
        if is_seller_no_awareness(r) and concern_tier(r) != "none"
    ]
    if leaked:
        report.warn("seller-no-awareness", f"seller no-awareness records classified as concerns: {', '.join(leaked[:5])}")


def check_neutral_facts_not_concerns(analysis: dict[str, Any], data: dict[str, Any], report: Report) -> None:
    """Existence / capability / identity / historical-financing facts stay neutral."""
    records_by_id = {str(r.get("evidence_id")): r for r in data.get("evidence_records", []) or []}
    offenders = []
    for record in data.get("evidence_records", []) or []:
        if not is_neutral_existence_record(record):
            continue
        if concern_tier(record) == "material":
            offenders.append(f"{record.get('evidence_id')}: {str(record.get('normalized_fact'))[:60]}")
    if offenders:
        for item in offenders:
            report.error("neutral-not-concern", f"neutral existence fact treated as material concern: {item}")
    else:
        report.ok("neutral-not-concern", "existence/capability/identity facts are not auto-classified as concerns")

    # A finding whose entire evidence set is neutral existence facts must not
    # be a significant concern.
    bad = []
    for finding in analysis["findings"]:
        if finding["status"] != STATUS_SIGNIFICANT:
            continue
        linked = [records_by_id[e] for e in finding["evidence_ids"] if e in records_by_id]
        if linked and all(is_neutral_existence_record(r) for r in linked):
            bad.append(finding["finding_id"])
    for item in bad:
        report.error("neutral-not-concern", f"{item} is significant_concern but all evidence is neutral existence facts")


def check_unresolved_has_basis(analysis: dict[str, Any], report: Report) -> None:
    """Unresolved findings must point at a real discrepancy or missing item."""
    bad = []
    for finding in analysis["findings"]:
        if finding["status"] != STATUS_UNRESOLVED:
            continue
        if not (finding["difference_ids"] or finding["missing_ids"]):
            bad.append(f"{finding['finding_id']} ({finding['title'][:50]})")
    if bad:
        for item in bad:
            report.error("unresolved-has-basis", f"unresolved finding with no difference or missing reference: {item}")
    else:
        count = sum(1 for f in analysis["findings"] if f["status"] == STATUS_UNRESOLVED)
        report.ok("unresolved-has-basis", f"all {count} unresolved findings identify a discrepancy or missing confirmation")


def check_status_and_signal_vocabulary(analysis: dict[str, Any], report: Report) -> None:
    """Statuses, signals, and strengths must use the defined taxonomies."""
    bad = []
    for finding in analysis["findings"]:
        if finding["status"] not in ALL_STATUSES:
            bad.append(f"{finding['finding_id']} status={finding['status']}")
        if finding["repair_cost_signal"] not in ALL_REPAIR_SIGNALS:
            bad.append(f"{finding['finding_id']} signal={finding['repair_cost_signal']}")
        if finding["evidence_strength"] not in ALL_STRENGTHS:
            bad.append(f"{finding['finding_id']} strength={finding['evidence_strength']}")
    for cat in analysis["categories"]:
        if cat["status"] not in ALL_STATUSES:
            bad.append(f"category {cat['key']} status={cat['status']}")
        if cat["evidence_strength"] not in ALL_STRENGTHS:
            bad.append(f"category {cat['key']} strength={cat['evidence_strength']}")
    if bad:
        for item in bad:
            report.error("taxonomy-vocabulary", item)
    else:
        report.ok("taxonomy-vocabulary", "all statuses, repair signals, and strength labels are in-vocabulary")


def check_amount_kinds_distinct(data: dict[str, Any], report: Report) -> None:
    """Repair quotes, historical costs, financing, and taxes stay distinct."""
    kinds: dict[str, list[str]] = {}
    for item in data.get("quoted_amounts", []) or []:
        kind = amount_kind(item)
        kinds.setdefault(kind, []).append(str(item.get("amount_id")))

    if "repair_quote" in kinds and "historical_cost" in kinds:
        report.ok(
            "amount-kinds-distinct",
            f"repair quotes ({len(kinds['repair_quote'])}) and historical costs ({len(kinds['historical_cost'])}) classified separately",
        )
    elif kinds:
        report.ok("amount-kinds-distinct", f"amount kinds present: {', '.join(sorted(kinds))}")

    # The description names a financial instrument; the inferred kind must agree.
    instrument_markers: list[tuple[list[str], str, str]] = [
        (["deed of trust", "heloc", "equity line", "mortgage", "loan"], "financing", "financing instrument"),
        (["property tax", "annual tax", "tax bill"], "tax", "tax amount"),
        (["hoa", "dues"], "hoa", "HOA amount"),
    ]
    for item in data.get("quoted_amounts", []) or []:
        desc = str(item.get("description", "")).lower()
        declared = str(item.get("amount_type", "")).lower()
        kind = amount_kind(item)
        for markers, expected, label in instrument_markers:
            if any(m in desc for m in markers) and kind != expected:
                report.error(
                    "amount-kinds-distinct",
                    f"{item.get('amount_id')} describes a {label} but was classified as {kind} "
                    f"(amount_type={declared!r}, description={desc[:50]!r})",
                )
                break

    # A repair quote must not be built from a purchase/financing instrument.
    for item in data.get("quoted_amounts", []) or []:
        if amount_kind(item) != "repair_quote":
            continue
        desc = str(item.get("description", "")).lower()
        if any(k in desc for k in ["deed of trust", "property tax", "purchase price", "heloc", "equity line"]):
            report.error(
                "amount-kinds-distinct",
                f"{item.get('amount_id')} classified as repair_quote but description reads as financing/tax/purchase: {desc[:60]}",
            )


def check_no_amount_double_counting(data: dict[str, Any], report: Report) -> None:
    """Line items belonging to a parent total must not be summed with it."""
    amounts = [a for a in data.get("quoted_amounts", []) or [] if isinstance(a, dict)]
    by_id = {str(a.get("amount_id")): a for a in amounts}

    problems = []
    for item in amounts:
        parent_id = str(item.get("parent_amount_id") or "").strip()
        if parent_id and parent_id not in ("", "none"):
            if parent_id not in by_id:
                problems.append(f"{item.get('amount_id')} references unknown parent {parent_id}")
                continue
            if not is_itemized_amount(item):
                problems.append(f"{item.get('amount_id')} has a parent but is not treated as itemized")

    # Children must not exceed their declared parent total.
    for parent_id, parent in by_id.items():
        children = [a for a in amounts if str(a.get("parent_amount_id") or "") == parent_id]
        if not children:
            continue
        parent_total = amount_value(parent)
        child_sum = sum(v for v in (amount_value(c) for c in children) if v is not None)
        if parent_total is not None and child_sum > parent_total + 0.01:
            problems.append(
                f"children of {parent_id} sum to {child_sum:,.0f}, exceeding parent total {parent_total:,.0f}"
            )

    if problems:
        for item in problems:
            report.error("no-double-counting", item)
    else:
        itemized = sum(1 for a in amounts if is_itemized_amount(a))
        report.ok("no-double-counting", f"{itemized} itemized amounts correctly linked to parent totals")


def _scan_text(label: str, value: str, report: Report, seen: set[str]) -> None:
    lowered = value.lower()
    for pattern, kind in ACTION_PATTERNS:
        match = re.search(pattern, lowered)
        if match:
            key = f"{label}:{match.group(0)}"
            if key in seen:
                continue
            seen.add(key)
            report.error("no-action-language", f"{kind} in {label}: \"{match.group(0)}\"")


def check_no_action_language(analysis: dict[str, Any], report: Report) -> None:
    """No Layer 2 generated text may contain buyer-action language.

    Only Layer 2 generated strings are scanned. Quoted Layer 1 source text is
    excluded, because a source's own recommendation is evidence, not advice.
    """
    seen: set[str] = set()
    _scan_text("property_synthesis", analysis["property_synthesis"], report, seen)

    for finding in analysis["findings"]:
        _scan_text(f"{finding['finding_id']}.title", finding["title"], report, seen)
        _scan_text(f"{finding['finding_id']}.summary", finding["summary"], report, seen)

    for cat in analysis["categories"]:
        _scan_text(f"{cat['key']}.phrase", cat.get("phrase", ""), report, seen)
        _scan_text(f"{cat['key']}.signal", cat.get("repair_cost_display", ""), report, seen)

    if not any(e.startswith("[no-action-language]") for e in report.errors):
        report.ok("no-action-language", "generated findings, phrases, and synthesis contain no buyer-action language")


def check_html_output(html_path: Path, report: Report) -> None:
    """Optional check on rendered HTML: removed concepts must be gone."""
    if not html_path.exists():
        report.error("html", f"file not found: {html_path}")
        return
    html = html_path.read_text(encoding="utf-8")

    banned = {
        "No-Repair Confidence": "removed metric",
        "star-filled": "star rating markup",
        "quality-issues-": "issue-count color class",
        "Looks okay": "old summary label",
        "Problems noted": "old summary label",
        "Repair or money signals": "old summary label",
    }
    found = [f"{needle} ({why})" for needle, why in banned.items() if needle in html]
    if found:
        for item in found:
            report.error("html-no-legacy", f"rendered HTML still contains {item}")
    else:
        report.ok("html-no-legacy", "no star ratings, No-Repair Confidence, or issue-count coloring in HTML")

    if re.search(r"Issues:\s*\d", html):
        report.error("html-no-legacy", "rendered HTML still shows 'Issues: n'")

    # Required new structure.
    for anchor, label in [
        ('id="key-findings"', "Key Findings section"),
        ('id="property-quality"', "Property Quality Overview section"),
        ('id="open-questions"', "Open Questions section"),
        ('id="cross-document-differences"', "Cross-Document Differences section"),
        ('id="report-details"', "Report Details section"),
    ]:
        if anchor not in html:
            report.error("html-structure", f"missing {label} ({anchor})")

    if '<details class="finding-evidence"' not in html:
        report.error("html-structure", "no collapsible evidence drill-down found")
    else:
        report.ok("html-structure", "collapsible evidence drill-down present")

    # Section order.
    order = ["property-overview", "key-findings", "property-quality", "open-questions", "cross-document-differences", "how-to-read"]
    positions = [(a, html.find(f'id="{a}"')) for a in order]
    if all(p >= 0 for _, p in positions):
        if [p for _, p in positions] == sorted(p for _, p in positions):
            report.ok("html-structure", "first-screen section order is correct")
        else:
            report.error("html-structure", f"section order wrong: {[a for a, _ in sorted(positions, key=lambda x: x[1])]}")


# --------------------------------------------------------------------------
# Self-test: synthetic cases that must be caught
# --------------------------------------------------------------------------

def run_self_test() -> int:
    """Verify each guard actually fires on a violating input."""
    cases: list[tuple[str, dict[str, Any], str]] = []

    # Seller no-awareness must not be favorable.
    cases.append((
        "seller no-awareness alone",
        {
            "schema_version": "1.1",
            "property": {"address": "Test"},
            "documents": [{"document_id": "DOC-001", "document_type": "tds"}],
            "evidence_records": [{
                "evidence_id": "EV-001", "category": "structure", "statement_type": "seller_report",
                "normalized_fact": "Seller reported no awareness of structural defects",
                "claim_response": "no", "sources": [{"document_id": "DOC-001"}],
            }],
        },
        "must_not_be_favorable",
    ))

    # Neutral existence fact must not be a concern.
    cases.append((
        "solar exists (neutral)",
        {
            "schema_version": "1.1",
            "property": {"address": "Test"},
            "documents": [{"document_id": "DOC-001", "document_type": "tds"}],
            "evidence_records": [{
                "evidence_id": "EV-001", "category": "solar", "statement_type": "seller_report",
                "normalized_fact": "Seller is aware of renewable energy improvements",
                "claim_response": "yes", "sources": [{"document_id": "DOC-001"}],
            }],
        },
        "must_not_be_concern",
    ))

    failures = 0
    for label, payload, expectation in cases:
        analysis = build_analysis(payload, "self-test")
        findings = analysis["findings"]
        if not findings:
            print(f"  FAIL  {label}: no findings produced")
            failures += 1
            continue
        status = findings[0]["status"]
        if expectation == "must_not_be_favorable" and status == STATUS_FAVORABLE:
            print(f"  FAIL  {label}: classified favorable")
            failures += 1
        elif expectation == "must_not_be_concern" and status == STATUS_SIGNIFICANT:
            print(f"  FAIL  {label}: classified significant_concern")
            failures += 1
        else:
            print(f"  ok    {label}: status={status}")

    # Action-language detector must fire.
    probe = Report()
    seen: set[str] = set()
    _scan_text("probe", "Buyer should request current payoff before closing.", probe, seen)
    if not probe.errors:
        print("  FAIL  action-language detector did not fire on a directive")
        failures += 1
    else:
        print(f"  ok    action-language detector fired ({len(probe.errors)} matches)")

    # Clean Layer 2 phrasing must not trip the detector.
    clean = Report()
    _scan_text("probe", "Current payoff confirmation was not identified.", clean, set())
    if clean.errors:
        print(f"  FAIL  detector false-positive on neutral phrasing: {clean.errors}")
        failures += 1
    else:
        print("  ok    detector accepts neutral Layer 2 phrasing")

    print()
    print("SELF-TEST FAILED" if failures else "SELF-TEST PASSED")
    return 1 if failures else 0


# --------------------------------------------------------------------------

def check_evidence_display_coverage(analysis: dict, data: dict, report: "Report") -> None:
    """Every evidence record must have a Layer 2 heading, and headings must not
    turn unknown / no-awareness statements into affirmative facts."""
    display = analysis.get("evidence_display", {}) or {}
    records = [item for item in data.get("evidence_records", []) or [] if isinstance(item, dict)]
    missing = [
        str(record.get("evidence_id"))
        for record in records
        if not str((display.get(str(record.get("evidence_id"))) or {}).get("heading", "")).strip()
    ]
    if missing:
        report.errors.append(
            f"[display-coverage] {len(missing)} evidence records have no display heading: {missing[:5]}"
        )
        return

    hedges = ("no awareness", "unknown", "uncertain", "not aware", "did not", "could not", "no representation")
    flipped = []
    for record in records:
        evidence_id = str(record.get("evidence_id"))
        fact = str(record.get("normalized_fact") or "").lower()
        heading = str((display.get(evidence_id) or {}).get("heading", "")).lower()
        if any(hedge in fact for hedge in hedges) and not any(hedge in heading for hedge in hedges):
            flipped.append(evidence_id)
    if flipped:
        report.errors.append(
            f"[display-preserves-hedging] headings dropped an unknown/no-awareness qualifier: {flipped[:5]}"
        )
    else:
        report.passed.append(
            f"[display-coverage] all {len(records)} evidence records have headings that preserve hedging"
        )


# Property-specific literals must never be hardcoded in Layer 2 code: a rule
# written for one disclosure package silently stops matching on the next
# property, leaving raw attribution or — worse — rewriting a different
# sentence that happens to look similar.
_POLLUTION_PATTERNS = [
    (r"\b(?:City|County|Town)\s+of\s+[A-Z][a-z]+", "a specific municipality"),
    (r"\bGoodLeap\b|\bSunrun\b|\bTesla\b|\bSolarCity\b", "a specific vendor"),
    # A bare 4-digit year in a string literal. Excludes CSS/unicode escapes
    # (\2014) and hyphenated ranges.
    (r"(?<![\\\d.])\b(?:19|20)\d{2}\b(?!\s*[-–]\s*\d)", "a specific year"),
    (r"\$\s?\d[\d,]{2,}", "a specific dollar amount"),
    (r"\b\d+\s+degrees\b", "a specific measurement"),
]

# Lines that legitimately mention such literals: taxonomy keywords Layer 1
# emits, and the comments explaining why hardcoding is banned.
_POLLUTION_ALLOW = ("#", '"""', "before 1978", "lead-based")


def check_renderer_source_purity(report: "Report") -> None:
    """Guard against re-introducing property-specific literals into Layer 2."""
    root = Path(__file__).resolve().parent
    findings: list[str] = []
    for name in ("render_analysis_report.py", "analysis_model.py"):
        path = root / name
        if not path.exists():
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            stripped = line.strip()
            if not stripped or any(token in stripped for token in _POLLUTION_ALLOW):
                continue
            for pattern, description in _POLLUTION_PATTERNS:
                if re.search(pattern, stripped):
                    findings.append(f"{name}:{number} hardcodes {description}: {stripped[:80]}")
                    break
    if findings:
        for item in findings[:6]:
            report.errors.append(f"[source-purity] {item}")
    else:
        report.passed.append(
            "[source-purity] no property-specific literals hardcoded in the model or renderer"
        )


# --------------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("json_path", type=Path, nargs="?", help="Path to property_evidence.json")
    parser.add_argument("--html", type=Path, help="Also validate a rendered HTML report")
    parser.add_argument("--self-test", action="store_true", help="Run built-in guard tests")
    parser.add_argument("--quiet", action="store_true", help="Only print failures")
    args = parser.parse_args()

    if args.self_test:
        print("Layer 2 validator self-test")
        print("=" * 60)
        return run_self_test()

    if not args.json_path:
        parser.error("json_path is required unless --self-test is used")

    data = json.loads(args.json_path.read_text(encoding="utf-8"))
    analysis = build_analysis(data, "validation")
    report = Report()

    check_referential_integrity(analysis, data, report)
    check_findings_have_evidence(analysis, report)
    check_no_evidence_count_as_findings(analysis, report)
    check_not_applicable_not_favorable(analysis, report)
    check_seller_no_awareness_not_favorable(analysis, data, report)
    check_neutral_facts_not_concerns(analysis, data, report)
    check_unresolved_has_basis(analysis, report)
    check_status_and_signal_vocabulary(analysis, report)
    check_amount_kinds_distinct(data, report)
    check_no_amount_double_counting(data, report)
    check_no_action_language(analysis, report)
    check_evidence_display_coverage(analysis, data, report)
    check_renderer_source_purity(report)
    if args.html:
        check_html_output(args.html, report)

    counts = analysis["counts"]
    print(f"Layer 2 validation: {args.json_path.name}")
    print("=" * 60)
    print(
        f"{counts['evidence_records']} evidence records -> {counts['findings']} findings "
        f"across {len(analysis['categories'])} categories"
    )
    print()

    if not args.quiet:
        for line in report.passed:
            print(f"  PASS  {line}")
    for line in report.warnings:
        print(f"  WARN  {line}")
    for line in report.errors:
        print(f"  FAIL  {line}")

    print()
    print(f"{len(report.passed)} passed, {len(report.warnings)} warnings, {len(report.errors)} errors")
    return 1 if report.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
