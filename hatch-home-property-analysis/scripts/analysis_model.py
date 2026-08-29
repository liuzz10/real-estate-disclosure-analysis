#!/usr/bin/env python3
"""Hatch Home Layer 2 analysis model.

Turns Layer 1 atomic evidence records into a smaller set of buyer-facing
analytical findings, category rollups, open questions, and material
cross-document differences.

Boundary: this module describes what the documents establish. It never
produces buyer actions, recommendations, risk scores, or offer strategy.
Layer 1 evidence is never mutated or merged here; clustering is a Layer 2
presentation/analysis construct only.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Iterable

SCHEMA_VERSION = "2.0"

# --------------------------------------------------------------------------
# Section / category mapping (kept in sync with the renderer)
# --------------------------------------------------------------------------

SECTION_DEFS: list[tuple[str, str, set[str]]] = [
    ("structure_foundation", "Structure / Foundation", {"structure", "foundation"}),
    ("roof_attic", "Roof / Attic", {"roof_attic"}),
    ("exterior_site_drainage", "Exterior / Site / Drainage", {"exterior", "site", "grading_drainage", "boundaries_encroachments", "accessory_structures", "adu"}),
    ("water_moisture", "Water / Moisture", {"water_moisture", "mold"}),
    ("plumbing", "Plumbing", {"plumbing", "sewer_septic", "utilities"}),
    ("electrical", "Electrical", {"electrical"}),
    ("hvac", "HVAC", {"hvac"}),
    ("water_heater", "Water Heater", {"water_heater"}),
    ("interior_appliances", "Interior / Appliances", {"interior", "appliances", "windows_doors", "fireplace_chimney", "pool_spa"}),
    ("wdo_pest", "WDO / Pest", {"wdo_pest"}),
    ("solar", "Solar", {"solar"}),
    ("permits_renovations", "Permits / Renovations", {"permits_renovations", "code_violations"}),
    ("title_liens_taxes", "Title / Liens / Taxes", {"title", "easements", "liens_encumbrances", "taxes_assessments", "occupancy_tenancy", "legal_disputes"}),
    ("hoa", "HOA", {"hoa", "insurance"}),
    ("hazards_environmental", "Natural Hazards / Environmental", {"natural_hazards", "seismic", "fire_wildfire", "environmental", "lead", "asbestos", "neighborhood_nuisances"}),
    ("safety_compliance", "Safety / Compliance", {"safety_compliance"}),
    ("property_identity_mls", "Property Identity / MLS", {"property_identity", "mls_property_marketing"}),
    ("other", "Other", {"other"}),
]

SECTION_ORDER = [key for key, _, _ in SECTION_DEFS]
SECTION_LABELS = {key: label for key, label, _ in SECTION_DEFS}
CATEGORY_TO_SECTION = {category: key for key, _, categories in SECTION_DEFS for category in categories}
DEFAULT_SECTION = "other"

PHYSICAL_SECTIONS = {
    "structure_foundation",
    "roof_attic",
    "exterior_site_drainage",
    "water_moisture",
    "plumbing",
    "electrical",
    "hvac",
    "water_heater",
    "interior_appliances",
    "wdo_pest",
    "solar",
    "safety_compliance",
}


def section_for_category(category: Any) -> str:
    return CATEGORY_TO_SECTION.get(str(category or "").strip().lower(), DEFAULT_SECTION)


# --------------------------------------------------------------------------
# Analytical status taxonomy
# --------------------------------------------------------------------------

STATUS_SIGNIFICANT = "significant_concern"
STATUS_NOTABLE = "notable"
STATUS_FAVORABLE = "favorable"
STATUS_NEUTRAL = "neutral_context"
STATUS_UNRESOLVED = "unresolved"
STATUS_NOT_APPLICABLE = "not_applicable"

STATUS_DEFS: dict[str, dict[str, Any]] = {
    STATUS_SIGNIFICANT: {"label": "Significant Concern", "slug": "significant-concern", "rank": 0},
    STATUS_UNRESOLVED: {"label": "Unresolved", "slug": "unresolved", "rank": 1},
    STATUS_NOTABLE: {"label": "Notable", "slug": "notable", "rank": 2},
    STATUS_NEUTRAL: {"label": "Neutral / Context", "slug": "neutral", "rank": 3},
    STATUS_FAVORABLE: {"label": "Favorable", "slug": "favorable", "rank": 4},
    STATUS_NOT_APPLICABLE: {"label": "N/A", "slug": "not-applicable", "rank": 5},
}

ALL_STATUSES = list(STATUS_DEFS)


def status_label(status: str) -> str:
    return STATUS_DEFS.get(status, STATUS_DEFS[STATUS_NEUTRAL])["label"]


def status_slug(status: str) -> str:
    return STATUS_DEFS.get(status, STATUS_DEFS[STATUS_NEUTRAL])["slug"]


def status_rank(status: str) -> int:
    return STATUS_DEFS.get(status, STATUS_DEFS[STATUS_NEUTRAL])["rank"]


# --------------------------------------------------------------------------
# Repair / cost signal taxonomy
# --------------------------------------------------------------------------

SIGNAL_NONE = "none_documented"
SIGNAL_MENTIONED = "repair_mentioned"
SIGNAL_RECOMMENDED = "repair_recommended_by_source"
SIGNAL_QUOTED = "quoted"
SIGNAL_AUTHORIZED = "authorized"
SIGNAL_COMPLETED = "completed"
SIGNAL_UNKNOWN = "status_unknown"
SIGNAL_NOT_APPLICABLE = "not_applicable"

REPAIR_SIGNAL_DEFS: dict[str, dict[str, Any]] = {
    SIGNAL_NONE: {"label": "None documented", "rank": 0},
    SIGNAL_MENTIONED: {"label": "Repair mentioned", "rank": 1},
    SIGNAL_RECOMMENDED: {"label": "Repair recommended by source", "rank": 2},
    SIGNAL_UNKNOWN: {"label": "Status unknown", "rank": 3},
    SIGNAL_QUOTED: {"label": "Quoted", "rank": 4},
    SIGNAL_AUTHORIZED: {"label": "Authorized", "rank": 5},
    SIGNAL_COMPLETED: {"label": "Completed", "rank": 6},
    SIGNAL_NOT_APPLICABLE: {"label": "Not applicable", "rank": -1},
}

ALL_REPAIR_SIGNALS = list(REPAIR_SIGNAL_DEFS)


def repair_signal_label(signal: str) -> str:
    return REPAIR_SIGNAL_DEFS.get(signal, REPAIR_SIGNAL_DEFS[SIGNAL_NONE])["label"]


def repair_signal_rank(signal: str) -> int:
    return REPAIR_SIGNAL_DEFS.get(signal, REPAIR_SIGNAL_DEFS[SIGNAL_NONE])["rank"]


# --------------------------------------------------------------------------
# Evidence strength taxonomy
# --------------------------------------------------------------------------

STRENGTH_STRONG = "strong"
STRENGTH_MODERATE = "moderate"
STRENGTH_LIMITED = "limited"
STRENGTH_MIXED = "mixed"
ALL_STRENGTHS = [STRENGTH_STRONG, STRENGTH_MODERATE, STRENGTH_LIMITED, STRENGTH_MIXED]

STRENGTH_LABELS = {
    STRENGTH_STRONG: "Strong Evidence",
    STRENGTH_MODERATE: "Moderate Evidence",
    STRENGTH_LIMITED: "Limited Evidence",
    STRENGTH_MIXED: "Mixed Evidence",
}


def strength_label(value: str) -> str:
    return STRENGTH_LABELS.get(value, STRENGTH_LABELS[STRENGTH_MODERATE])


# --------------------------------------------------------------------------
# Source-type sets
# --------------------------------------------------------------------------

PROFESSIONAL_TYPES = {
    "agent_observation",
    "inspector_observation",
    "specialist_observation",
    "professional_opinion",
}
DOCUMENTED_TYPES = {
    "permit_record",
    "title_record",
    "contract_term",
    "mls_statement",
    "nhd_record",
    "public_record",
    "documented_record",
}
RECORD_CONTEXT_TYPES = {
    "mls_statement",
    "nhd_record",
    "public_record",
    "title_record",
    "contract_term",
}

NO_AWARENESS_RESPONSES = {"no", "none", "not_aware", "not aware", "no_awareness", "unknown", "dont_know", "don't know", "do_not_know"}
NOT_APPLICABLE_RESPONSES = {"not_applicable", "n/a", "na"}
AWARENESS_RESPONSES = {"yes", "present", "aware", "disclosed"}

# --------------------------------------------------------------------------
# Keyword tiers
# --------------------------------------------------------------------------

MATERIAL_CLASS_VALUES = {
    "repair",
    "safety_issue",
    "section_i",
    "section_ii",
}
NOTABLE_CLASS_VALUES = {
    "further_inspection",
    "deferred_cost",
    "monitor",
}

MATERIAL_KEYWORDS = {
    "active leak",
    "appears to leak",
    "asbestos containing",
    "beetle",
    "cracked",
    "corrosion",
    "damage",
    "damaged",
    "deteriorated",
    "deterioration",
    "dry rot",
    "dryrot",
    "elevated moisture",
    "exposed wiring",
    "failed",
    "fungus",
    "improper",
    "improperly",
    "inoperative",
    "installed incorrectly",
    "incorrectly installed",
    "infestation",
    "leak",
    "leakage",
    "leaking",
    "mold growth",
    "moisture intrusion",
    "not strapped",
    "offset",
    "double tapped",
    "double-tapped",
    "open ground",
    "reversed polarity",
    "rot",
    "safety hazard",
    "section i",
    "section ii",
    "settlement",
    "sloping",
    "standing water",
    "subfloor damage",
    "termite",
    "ungrounded",
    "unprotected",
    "water damage",
    "water intrusion",
    "water stain",
    "water stains",
    "wood-boring",
    "wood boring",
    "wood destroying",
}

NOTABLE_KEYWORDS = {
    "aging",
    "could not determine",
    "could not inspect",
    "deferred cost",
    "did not inspect",
    "end of expected life",
    "further inspection",
    "high maintenance",
    "inaccessible",
    "last half of expected life",
    "limited inspection",
    "missing",
    "monitor",
    "near the end of",
    "no representation",
    "not inspected",
    "past its expected",
    "peeling",
    "prior repair",
    "previously repaired",
    "restrict inspection",
    "restricted inspection",
    "unable to determine",
    "wear",
    "worn",
}

# Facts that describe existence, capability, identity, or historical
# financing. These are context unless separate material evidence applies.
NEUTRAL_EXISTENCE_KEYWORDS = {
    "can support",
    "will support",
    "capable of supporting",
    "structurally adequate",
    "renewable energy",
    "installation company",
    "system size",
    "type of system",
    "year built",
    "square footage",
    "lot size",
    "title vesting",
    "vesting",
    "zoning",
    "purchase price",
    "loan amount",
    "monthly payment",
    "deed of trust",
    "alterations were made",
    "alterations made",
    "improvements were made",
    "is located within",
    "lies within",
    "located in a",
    "designated area",
}

PASS_CLASS_VALUES = {"passed", "inspection_passed", "completed", "finaled", "cleared", "clearance"}
PASS_KEYWORDS = {
    "clearance issued",
    "certificate of completion",
    "completed",
    "finaled",
    "notice of work completed",
    "passed",
    "permit finaled",
    "repairs completed",
    "work completed",
}
FAVORABLE_KEYWORDS = {
    "no balance due",
    "no lien",
    "no other type of lien",
    "no ppa",
    "no power purchase agreement",
    "owner-owned",
    "paid in full",
    "will be in compliance",
}

REPAIR_RECOMMENDATION_KEYWORDS = {
    "bring into full compliance",
    "brought into full compliance",
    "install",
    "recommend repair",
    "remediate",
    "remediation",
    "repair",
    "repaired",
    "replace",
    "replaced",
    "replacement",
    "update",
}
AUTHORIZATION_KEYWORDS = {"work authorization", "authorized", "authorization"}
QUOTE_KEYWORDS = {"quote", "quoted", "bid", "estimate", "proposal", "itemized work"}

LIMITATION_KEYWORDS = {
    "could not determine",
    "could not inspect",
    "did not inspect",
    "inaccessible",
    "no representation",
    "not inspected",
    "restrict inspection",
    "unable to determine",
    "unknown",
}

MISSING_CONFIRMATION_KEYWORDS = {
    "clearance",
    "completion",
    "payoff",
    "paid in full",
    "reconveyance",
    "final",
    "permission to operate",
    "pto",
    "certificate",
    "reserve study",
}

GENERIC_SUBCATEGORY_VALUES = {"", "none", "other", "unknown", "unclear", "n/a", "na", "not_applicable"}
MINOR_DIFFERENCE_TYPES = {"wording", "wording_variation", "formatting", "rounding", "minor", "terminology"}


# --------------------------------------------------------------------------
# Small text helpers (kept local so this module stays importable standalone)
# --------------------------------------------------------------------------

def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        stripped = value.strip()
        return "" if stripped.lower() in {"none", "null", "n/a", "na", "unknown", "-"} else stripped
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        return "; ".join(part for part in (_text(item) for item in value.values()) if part)
    if isinstance(value, (list, tuple, set)):
        return "; ".join(part for part in (_text(item) for item in value) if part)
    return str(value)


def _compact(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _lower_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = [value]
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        items = [value]
    return [_text(item).strip().lower() for item in items if _text(item).strip()]


def humanize_token(value: Any) -> str:
    rendered = _text(value).replace("_", " ").replace("-", " ").strip()
    return _compact(rendered)


def classification_values(record: dict[str, Any]) -> set[str]:
    values = set()
    for item in record.get("source_classifications", []) or []:
        if isinstance(item, dict):
            value = str(item.get("value", "")).strip().lower()
            if value:
                values.add(value)
    return values


def record_search_text(record: dict[str, Any]) -> str:
    parts = [
        record.get("normalized_fact"),
        record.get("raw_source_text"),
        record.get("notes"),
        record.get("recommendation"),
        record.get("inspection_status"),
        record.get("permit_status"),
        record.get("value"),
    ]
    haystack = _text(parts).lower()
    haystack += " " + " ".join(classification_values(record))
    # A record's own attribution name is not evidence about the property: a
    # vendor whose trade name contains a condition word would otherwise make
    # every note that merely cites it read as that condition.
    return strip_source_names(haystack, _record_source_names(record))


_KEYWORD_PATTERNS: dict[str, re.Pattern[str]] = {}

# Qualifiers that turn a condition word into the absence of that condition, a
# hypothetical, or a scope statement rather than an observed finding. An
# inspector writing "no active leaks were observed" or "the risk of valve
# failure" has not reported a leak or a failure.
_NEGATING_QUALIFIERS = (
    "no ", "not ", "none ", "without ", "free of ", "absent ",
    "risk of ", "potential ", "possibility of ", "possible ",
    "in the event of ", "if ", "could ", "may ", "might ", "would ",
    "prevent ", "preventing ", "protect against ", "guard against ",
    "no testing for ", "no evidence of ", "no visible ", "no signs of ",
    "no indications of ", "no reportable ", "no material ",
)

# Distance in characters to look back for a negating qualifier. Long enough to
# span "no significant reportable deficiencies noted with the ..." and short
# enough not to reach into a neighbouring clause.
_NEGATION_WINDOW = 60


def _is_negated_mention(haystack: str, start: int) -> bool:
    window = haystack[max(0, start - _NEGATION_WINDOW):start]
    # Clause boundaries stop a negation from carrying over.
    for boundary in (";", " but ", " however ", " although ", " while "):
        cut = window.rfind(boundary)
        if cut != -1:
            window = window[cut + len(boundary):]
    return any(qualifier in window for qualifier in _NEGATING_QUALIFIERS)


# Layer 1 statement_polarity values that mean the source did not assert the
# subject as an observed present condition.
NON_ASSERTING_POLARITIES = {"negates", "conditional"}


def statement_polarity(record: dict[str, Any]) -> str:
    """What the source does with the subject: affirms, negates, conditional, describes.

    Layer 1 reads the sentence and records this. Layer 2 must not re-derive it
    from the fact text: _NEGATING_QUALIFIERS is a prefix list and no such list
    covers every phrasing a report may use. On one package it read "the report
    states the absence of any water leakage", "leakage was ruled out", and
    "neither leakage nor staining was observed" as observed leaks.
    """
    return _text(record.get("statement_polarity")).lower()


def asserts_condition(record: dict[str, Any]) -> bool:
    """Whether the source asserts the subject as a present, observed condition.

    Falls back to the keyword-window scan only when Layer 1 supplies no polarity,
    so a schema 1.1 file still analyses, with the older behaviour and its known
    blind spots.
    """
    polarity = statement_polarity(record)
    if polarity in NON_ASSERTING_POLARITIES:
        return False
    if polarity in {"affirms", "describes"}:
        return True
    return True  # No polarity recorded: leave the decision to the keyword scan.


def has_polarity(record: dict[str, Any]) -> bool:
    return statement_polarity(record) in {"affirms", "negates", "conditional", "describes"}


# Source-attribution names seen in the package currently being analysed.
# Registered once per run by ``build_analysis`` so that a record citing a
# vendor other than its own ``reported_by`` -- a waiver naming the inspection
# and pest firms, a scope note naming the contractor -- is also masked.
_PACKAGE_SOURCE_NAMES: set[str] = set()


def register_source_names(data: dict[str, Any]) -> None:
    _PACKAGE_SOURCE_NAMES.clear()
    _PACKAGE_SOURCE_NAMES.update(source_name_phrases(data))


def _record_source_names(record: dict[str, Any]) -> set[str]:
    names = set(_PACKAGE_SOURCE_NAMES)
    reported_by = _compact(_text(record.get("reported_by"))).lower()
    if len(reported_by) > 3:
        names.add(reported_by)
    return names


def _contains_keyword(haystack: str, keyword: str) -> bool:
    """Match a keyword on word boundaries rather than as a bare substring.

    A plain ``in`` test makes short condition words match inside unrelated
    longer words: ``rot`` matches "GFCI protection", ``leak`` matches "no
    active leaks were observed" only incidentally but also "leakage
    indicators", and ``offset`` matches "offsetting". Boundary matching keeps
    "dry rot" and "rotted" as hits while leaving "protection" alone.

    Trailing inflections are still matched, so ``crack`` covers "cracked" and
    ``leak`` covers "leaking", because the guard only applies to the letter
    immediately before the keyword and to letters that would extend it into a
    different stem.
    """
    if not keyword:
        return False
    pattern = _KEYWORD_PATTERNS.get(keyword)
    if pattern is None:
        pattern = re.compile(
            r"(?<![a-z])" + re.escape(keyword) + r"(?:s|es|ed|ing|ted|ment)?(?![a-z])"
        )
        _KEYWORD_PATTERNS[keyword] = pattern
    # An affirmative finding needs at least one mention that is not negated or
    # hypothetical. "No active leaks were observed, and no leakage was noted"
    # mentions leaks twice and reports none.
    return any(not _is_negated_mention(haystack, found.start()) for found in pattern.finditer(haystack))


def source_name_phrases(data: dict[str, Any]) -> set[str]:
    """Organization / author names this package uses to attribute statements.

    Derived from the package's own ``documents`` and ``reported_by`` values, so
    nothing here is tied to one property or one vendor.
    """
    phrases: set[str] = set()

    def add(value: Any) -> None:
        text = _compact(_text(value)).lower()
        if len(text) > 3:
            phrases.add(text)

    for document in data.get("documents", []) or []:
        if isinstance(document, dict):
            add(document.get("source_organization"))
            add(document.get("author"))
    for record in data.get("evidence_records", []) or []:
        if isinstance(record, dict):
            add(record.get("reported_by"))
    return phrases


def strip_source_names(haystack: str, phrases: Iterable[str]) -> str:
    """Remove source-attribution names from text before keyword matching.

    A vendor's trade name may itself contain a condition word -- a pest
    company named for the organism it treats, an inspection firm named for a
    defect it finds. Left in place, every invoice or scope note that merely
    names the vendor would read as evidence of that condition.
    """
    if not haystack:
        return haystack
    for phrase in sorted(phrases, key=len, reverse=True):
        if phrase and phrase in haystack:
            haystack = haystack.replace(phrase, " ")
    return haystack


def _matches(haystack: str, keywords: Iterable[str]) -> bool:
    return any(_contains_keyword(haystack, keyword) for keyword in keywords)


def statement_type(record: dict[str, Any]) -> str:
    return str(record.get("statement_type", "")).strip().lower()


def claim_response(record: dict[str, Any]) -> str:
    return str(record.get("claim_response") or record.get("value") or "").strip().lower()


# --------------------------------------------------------------------------
# Record-level classification
# --------------------------------------------------------------------------

def is_seller_report(record: dict[str, Any]) -> bool:
    return statement_type(record) == "seller_report"


def is_seller_no_awareness(record: dict[str, Any]) -> bool:
    """Seller reported no knowledge. Describes seller knowledge only."""
    return is_seller_report(record) and claim_response(record) in NO_AWARENESS_RESPONSES


def is_seller_awareness(record: dict[str, Any]) -> bool:
    return is_seller_report(record) and claim_response(record) in AWARENESS_RESPONSES


def is_not_applicable_record(record: dict[str, Any]) -> bool:
    return claim_response(record) in NOT_APPLICABLE_RESPONSES


def is_professional(record: dict[str, Any]) -> bool:
    return statement_type(record) in PROFESSIONAL_TYPES


def is_documented(record: dict[str, Any]) -> bool:
    return statement_type(record) in DOCUMENTED_TYPES


def has_material_class(record: dict[str, Any]) -> bool:
    values = classification_values(record)
    status = str(record.get("inspection_status", "")).strip().lower()
    if status:
        values.add(status)
    return bool(values & MATERIAL_CLASS_VALUES)


def has_notable_class(record: dict[str, Any]) -> bool:
    values = classification_values(record)
    status = str(record.get("inspection_status", "")).strip().lower()
    if status:
        values.add(status)
    return bool(values & NOTABLE_CLASS_VALUES)


def is_pass_or_completion_record(record: dict[str, Any]) -> bool:
    """A documented pass, completion, or clearance outcome.

    Structured status fields are authoritative. Free-text matching is
    deliberately narrow: a phrase such as "completed" can appear inside an
    unrelated seller disclosure sentence, which must not become a favorable
    outcome. Seller statements never establish a completion on their own.
    """
    values = classification_values(record)
    for key in ("permit_status", "inspection_status", "completion_status"):
        value = str(record.get(key, "")).strip().lower()
        if value:
            values.add(value)
    if values & PASS_CLASS_VALUES:
        return True
    if is_seller_report(record):
        return False
    # Require an explicit completion phrase, not a bare keyword.
    haystack = _text([record.get("normalized_fact"), record.get("inspection_status"), record.get("permit_status")]).lower()
    explicit = {
        "clearance issued",
        "certificate of completion",
        "notice of work completed",
        "permit finaled",
        "repairs completed",
        "work completed",
        "work was completed",
        "inspection passed",
        "passed inspection",
        "paid in full",
    }
    return _matches(haystack, explicit)


def is_neutral_existence_record(record: dict[str, Any]) -> bool:
    """Existence, capability, identity, or historical-financing facts."""
    haystack = record_search_text(record)
    if _matches(haystack, NEUTRAL_EXISTENCE_KEYWORDS):
        return True
    # Seller awareness of an improvement/alteration is not itself a defect.
    fact = _text(record.get("normalized_fact")).lower()
    if is_seller_awareness(record) and re.search(r"\b(alteration|addition|improvement|remodel|renovation|upgrade|solar|renewable)\b", fact):
        return True
    return False


# Contexts in which a condition word names a document, a report category, a
# rule heading, or a contract concept rather than reporting an observed
# condition at this property. "Termite Inspection Report" is a document title;
# "Fungus/Dryrot" in an unchecked findings table is a category label; "repair
# or replace any defect or damage" is a contract allocation of duty.
_NAMING_CONTEXT_PATTERNS = (
    # Document / report titles and the lists that enumerate them.
    r"(?:inspection|pest|wdo)\s+report\b",
    r"\breport\s+(?:scope|categories|classifications)\b",
    r"\blisting\s+(?:home|termite|inspection)\b",
    # Unchecked or enumerated finding categories.
    r"\b(?:none|any)\s+of\s+the\s+finding\s+categories\b",
    r"\bfinding\s+categories\b",
    r"\bcategories\s*\(",
    # Rule / section headings carried into the excerpt.
    r"\bs\.\s*water\s+damage\b",
    r"\bowner'?s\s+maintenance\s+manual\b",
    # Definitional statements about what a report does or does not cover.
    r"\bis\s+not\s+a\s+wood\s+destroying\s+organism\b",
    r"\boutside\s+the\s+scope\b",
    # Contractual allocation of repair duty rather than a reported condition.
    r"\brepair\s+or\s+replace\s+any\s+defect\b",
    r"\bwithout\s+warranties\b",
)


def _is_naming_context(haystack: str) -> bool:
    return any(re.search(pattern, haystack) for pattern in _NAMING_CONTEXT_PATTERNS)


def concern_tier(record: dict[str, Any]) -> str:
    """Return 'material', 'notable', or 'none'.

    Existence, identity, capability, seller-knowledge, and ordinary record
    facts do not become concerns on their own.
    """
    if is_seller_no_awareness(record) or is_not_applicable_record(record):
        return "none"
    if is_pass_or_completion_record(record) and not has_material_class(record):
        return "none"

    # Capability / existence / identity statements are context even when the
    # sentence happens to contain words like "support" or "loading", and even
    # when the source attached a classification to the document as a whole.
    if is_neutral_existence_record(record):
        return "none"

    haystack = record_search_text(record)
    # A condition word used to name a document, a report category, a rule
    # heading, or a contract term is not an observation about this property.
    # The source's own classification still governs when it set one.
    if not has_material_class(record) and not has_notable_class(record) and _is_naming_context(haystack):
        return "none"

    # Layer 1 read the sentence and recorded what the source does with its
    # subject. A negated or hypothetical statement is not an observed condition,
    # however the report worded it, so the polarity decides before any keyword
    # scan runs. Only the source's own classification outranks it: a report that
    # formally categorised a finding as material has asserted it.
    if has_polarity(record) and not asserts_condition(record):
        return "material" if has_material_class(record) else "none"

    if has_material_class(record) or _matches(haystack, MATERIAL_KEYWORDS):
        return "material"

    # Documentary/record statements are context unless materially adverse.
    if statement_type(record) in RECORD_CONTEXT_TYPES and not has_notable_class(record):
        return "none"

    if has_notable_class(record) or _matches(haystack, NOTABLE_KEYWORDS):
        return "notable"
    return "none"


def is_concern_record(record: dict[str, Any]) -> bool:
    return concern_tier(record) != "none"


def is_material_concern_record(record: dict[str, Any]) -> bool:
    return concern_tier(record) == "material"


def _property_value(prop: dict[str, Any], key: str) -> Any:
    """Read a property field that Layer 1 may wrap as a list of value objects.

    Layer 1 stores contested fields as [{"value": ..., "sources": [...]}, ...]
    to preserve materially different values. Take the first stated value.
    """
    raw = (prop or {}).get(key)
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                value = _text(item.get("value"))
                if value:
                    return value
            else:
                value = _text(item)
                if value:
                    return value
        return ""
    if isinstance(raw, dict):
        return _text(raw.get("value"))
    return raw


def is_favorable_record(record: dict[str, Any]) -> bool:
    """Affirmative favorable evidence.

    Deliberately narrow. Seller lack of awareness describes seller knowledge,
    not a confirmed condition. Public-record and advisory statements (NHD
    zone determinations, tax records, MLS facts) are neutral context even
    when the answer happens to be "not in a hazard zone" — an absence of a
    designation is not an affirmative favorable finding about the property.
    """
    if is_seller_no_awareness(record):
        return False
    if concern_tier(record) != "none":
        return False
    # Advisory/public-record statements describe status, not merit.
    if statement_type(record) in {"nhd_record", "public_record", "mls_statement", "title_record"}:
        return False
    if is_pass_or_completion_record(record):
        return True
    return _matches(record_search_text(record), FAVORABLE_KEYWORDS)


def has_repair_recommendation(record: dict[str, Any]) -> bool:
    if is_seller_no_awareness(record) or is_pass_or_completion_record(record):
        return False
    if "repair" in classification_values(record):
        return True
    recommendation = _text(record.get("recommendation")).lower()
    if not recommendation:
        return False
    return _matches(recommendation, REPAIR_RECOMMENDATION_KEYWORDS)


def record_bucket(record: dict[str, Any]) -> str:
    """Semantic bucket used for category summary grouping."""
    tier = concern_tier(record)
    if tier != "none" and is_professional(record):
        return "professional_findings"
    if is_seller_no_awareness(record) or is_seller_report(record):
        return "seller_reported"
    if is_favorable_record(record):
        return "favorable_evidence"
    if tier != "none":
        return "documented_findings"
    return "relevant_context"


# --------------------------------------------------------------------------
# Evidence strength
# --------------------------------------------------------------------------

def record_strength_score(record: dict[str, Any]) -> float:
    if is_professional(record) or is_documented(record):
        score = 4.0
    elif is_seller_report(record):
        score = 2.8
    else:
        score = 3.0

    confidence = str(record.get("extraction_confidence", "")).strip().lower()
    if confidence == "high":
        score += 0.6
    elif confidence == "medium":
        score += 0.1
    elif confidence == "low":
        score -= 0.8

    certainty = str(record.get("claim_certainty", "")).strip().lower()
    if certainty == "confirmed":
        score += 0.4
    elif certainty in {"possible", "uncertain", "unknown"}:
        score -= 0.6

    if _matches(record_search_text(record), LIMITATION_KEYWORDS):
        score -= 0.5
    return max(1.0, min(5.0, score))


def evidence_strength(
    records: list[dict[str, Any]],
    differences: list[dict[str, Any]] | None = None,
    missing: list[dict[str, Any]] | None = None,
) -> str:
    differences = differences or []
    missing = missing or []
    if not records:
        return STRENGTH_LIMITED

    material_conflict = any(is_material_difference(item) for item in differences)
    if material_conflict:
        return STRENGTH_MIXED

    average = sum(record_strength_score(record) for record in records) / len(records)
    independent_sources = len({
        str(source.get("document_id"))
        for record in records
        for source in record.get("sources", []) or []
        if isinstance(source, dict) and source.get("document_id")
    })
    professional = sum(1 for record in records if is_professional(record) or is_documented(record))

    if average >= 4.0 and professional and independent_sources >= 2:
        return STRENGTH_STRONG
    if average >= 3.9 and professional:
        return STRENGTH_STRONG
    if missing and average < 3.4:
        return STRENGTH_LIMITED
    if average >= 3.2:
        return STRENGTH_MODERATE
    return STRENGTH_LIMITED


# --------------------------------------------------------------------------
# Amounts
# --------------------------------------------------------------------------

AMOUNT_KINDS = {
    "repair_quote": "Documented repair quote",
    "historical_cost": "Historical system cost",
    "valuation": "Valuation / price amount",
    "financing": "Loan / deed-of-trust amount",
    "tax": "Property tax",
    "hoa": "HOA amount",
    "service_fee": "Report / service fee",
    "other": "Document-stated amount",
}

# Presentation order for amount groupings. Owned by the model so the renderer
# never enumerates kinds itself (and therefore cannot silently drop one).
AMOUNT_KIND_ORDER = [
    "repair_quote",
    "historical_cost",
    "valuation",
    "financing",
    "tax",
    "hoa",
    "service_fee",
    "other",
]


def amount_kind(item: dict[str, Any]) -> str:
    """Classify an amount by what it is, not by how large it is.

    Order matters: financing, tax, and valuation instruments are checked before
    generic price/cost wording, so a "deed of trust ... purchase price" or an
    "automated value estimate" description is not misread as a repair quote or
    a historical cost.
    """
    amount_type = str(item.get("amount_type", "")).strip().lower()
    haystack = " ".join([
        amount_type,
        str(item.get("description", "")).lower(),
        str(item.get("category", "")).lower(),
        str(item.get("financial_status", "")).lower(),
    ])
    # Normalize separators so snake_case enum values match spaced keywords.
    haystack = haystack.replace("_", " ").replace("-", " ")

    financing_keys = ["loan", "deed of trust", "deed_of_trust", "heloc", "equity line", "mortgage", "financing", "lien amount", "reconveyance"]
    tax_keys = ["property tax", "property_tax", "tax bill", "annual tax", "supplemental tax", "general and special taxes", "assessed value", "assessed total value"]
    hoa_keys = ["hoa", "dues", "special assessment"]
    repair_keys = ["quote", "bid", "estimate", "work authorization", "repair", "section i", "section ii", "proposal", "remediation"]
    historical_keys = ["historical", "original cost", "system cost"]
    # What the property, or an interest in it, is worth or is priced at. These
    # documents speak the same words as repair estimates -- "estimate", "price"
    # -- so they are separated out before the repair keys are consulted.
    valuation_keys = [
        "value estimate", "automated value", "automated valuation", "avm",
        "valuation", "appraised value", "appraisal", "market value",
        "list price", "listing price", "sales price", "sale price",
        "purchase price", "asking price",
    ]
    # A charge for producing a report is a service fee, not the price of any
    # corrective work. Checked before the repair keys so an inspection invoice
    # is not counted as a repair quote just because it came from the firm that
    # would perform the repairs.
    service_fee_keys = ["inspection fee", "inspection charge", "report fee", "transfer fee", "document fee", "demand fee", "processing fee", "move in", "move out"]

    if any(key in haystack for key in financing_keys):
        return "financing"
    if any(key in haystack for key in tax_keys):
        return "tax"
    # A sale price printed on an HOA demand is still a sale price, so valuation
    # wording is resolved before the HOA and service-fee buckets, which would
    # otherwise capture it by document type alone.
    if any(key in haystack for key in valuation_keys):
        return "valuation"
    if any(key in haystack for key in hoa_keys):
        return "hoa"
    if any(key in haystack for key in service_fee_keys):
        return "service_fee"
    if any(key in haystack for key in repair_keys):
        return "repair_quote"
    if any(key in haystack for key in historical_keys):
        return "historical_cost"
    if "tax" in haystack or "assessment" in haystack:
        return "tax"
    return "other"


def amount_kind_label(item: dict[str, Any]) -> str:
    return AMOUNT_KINDS[amount_kind(item)]


def is_itemized_amount(item: dict[str, Any]) -> bool:
    if str(item.get("scope_relationship", "")).strip().lower() == "line_item_of_total":
        return True
    if item.get("included_in_parent") is True:
        return True
    return bool(_text(item.get("parent_amount_id")))


def amount_value(item: dict[str, Any]) -> float | None:
    value = item.get("amount")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def format_money(value: Any, currency: str = "USD") -> str:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        symbol = "$" if str(currency).upper() in {"USD", ""} else f"{currency} "
        return f"{symbol}{value:,.0f}" if float(value).is_integer() else f"{symbol}{value:,.2f}"
    return _text(value)


def headline_amount(amounts: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Largest non-itemized repair quote, used for buyer-facing headlines.

    Never sums unrelated dollar values.
    """
    candidates = [
        item for item in amounts
        if amount_kind(item) == "repair_quote"
        and not is_itemized_amount(item)
        and amount_value(item) is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda item: amount_value(item) or 0.0)


# --------------------------------------------------------------------------
# Repair / cost signal
# --------------------------------------------------------------------------

def repair_cost_signal(
    records: list[dict[str, Any]],
    repairs: list[dict[str, Any]],
    amounts: list[dict[str, Any]],
    missing: list[dict[str, Any]] | None = None,
) -> str:
    missing = missing or []
    signals: set[str] = set()

    for event in repairs:
        completion = str(event.get("completion_status", "")).strip().lower()
        if completion in {"completed", "complete", "finaled", "done", "closed"}:
            signals.add(SIGNAL_COMPLETED)
        elif completion in {"unknown", "not_established", "none", ""}:
            signals.add(SIGNAL_UNKNOWN)
        if amount_value({"amount": event.get("quoted_cost")}) is not None or _text(event.get("quoted_cost")):
            signals.add(SIGNAL_QUOTED)
        if _text(event.get("contracted_cost")):
            signals.add(SIGNAL_AUTHORIZED)
        haystack = _text([event.get("description"), event.get("notes")]).lower()
        if _matches(haystack, AUTHORIZATION_KEYWORDS):
            signals.add(SIGNAL_AUTHORIZED)

    for item in amounts:
        if amount_kind(item) == "repair_quote":
            status = str(item.get("financial_status", "")).strip().lower()
            if status in {"paid", "completed"}:
                signals.add(SIGNAL_COMPLETED)
            elif _matches(str(item.get("description", "")).lower(), AUTHORIZATION_KEYWORDS):
                signals.add(SIGNAL_AUTHORIZED)
            else:
                signals.add(SIGNAL_QUOTED)

    for record in records:
        haystack = record_search_text(record)
        if is_pass_or_completion_record(record) and _matches(haystack, REPAIR_RECOMMENDATION_KEYWORDS):
            signals.add(SIGNAL_COMPLETED)
        if _matches(haystack, AUTHORIZATION_KEYWORDS):
            signals.add(SIGNAL_AUTHORIZED)
        if _matches(haystack, QUOTE_KEYWORDS) and amount_value(record) is not None:
            signals.add(SIGNAL_QUOTED)
        if has_repair_recommendation(record):
            signals.add(SIGNAL_RECOMMENDED)
        elif "repair" in haystack:
            signals.add(SIGNAL_MENTIONED)

    if not signals:
        return SIGNAL_NONE

    # A documented completion claim that the package does not confirm should
    # not read as settled.
    if SIGNAL_COMPLETED in signals and any(
        _matches(_text(item.get("description")).lower() + " " + _text(item.get("missing_type")).lower(), MISSING_CONFIRMATION_KEYWORDS)
        for item in missing
    ):
        signals.discard(SIGNAL_COMPLETED)
        signals.add(SIGNAL_UNKNOWN)

    return max(signals, key=repair_signal_rank)


def repair_signal_display(signal: str, amounts: list[dict[str, Any]]) -> str:
    label = repair_signal_label(signal)
    if signal in {SIGNAL_QUOTED, SIGNAL_AUTHORIZED, SIGNAL_COMPLETED}:
        item = headline_amount(amounts)
        if item:
            return f"{label} \u2014 {format_money(item.get('amount'), item.get('currency', 'USD'))}"
    return label


# --------------------------------------------------------------------------
# Differences and missing information
# --------------------------------------------------------------------------

def is_material_difference(item: dict[str, Any]) -> bool:
    difference_type = str(item.get("difference_type", "")).strip().lower()
    if difference_type in MINOR_DIFFERENCE_TYPES:
        return False
    summary = _text(item.get("summary"))
    return bool(summary or _text(item.get("topic")))


def unresolved_evidence_ids(differences: list[dict[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for item in differences:
        if not is_material_difference(item):
            continue
        if _text(item.get("resolution")):
            continue
        for evidence_id in item.get("evidence_ids", []) or []:
            value = _text(evidence_id)
            if value:
                ids.add(value)
    return ids


def missing_evidence_ids(missing: list[dict[str, Any]]) -> set[str]:
    ids: set[str] = set()
    for item in missing:
        raw = item.get("referenced_by", [])
        if isinstance(raw, str):
            raw = [raw]
        for evidence_id in raw or []:
            value = _text(evidence_id)
            if value.upper().startswith("EV-"):
                ids.add(value)
    return ids


# --------------------------------------------------------------------------
# Clustering: evidence records -> findings
# --------------------------------------------------------------------------

class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def add(self, key: str) -> None:
        self.parent.setdefault(key, key)

    def find(self, key: str) -> str:
        self.add(key)
        root = key
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[key] != root:
            self.parent[key], key = root, self.parent[key]
        return root

    def union(self, left: str, right: str) -> None:
        left_root, right_root = self.find(left), self.find(right)
        if left_root != right_root:
            self.parent[right_root] = left_root


def _normalized_place(record: dict[str, Any]) -> str:
    parts = _lower_list(record.get("location")) + _lower_list(record.get("component"))
    return "|".join(sorted(set(parts)))


def _meaningful_subcategory(record: dict[str, Any]) -> str:
    value = _text(record.get("subcategory")).strip()
    return "" if value.lower() in GENERIC_SUBCATEGORY_VALUES else value


# Relationship types that place two records on the same underlying subject, so
# clustering may merge them into one finding.
#
# Union-find is transitive: any type admitted here can chain records together
# through intermediates. Only types asserting sameness of subject, event, or
# report item belong, because A-B and B-C then imply a defensible A-C.
LINKING_RELATIONSHIP_TYPES = {
    "same_issue",
    "same_condition",
    "same_subject",
    "same_report_item",
    "supports",
    "supported_by",
    "follow_up_of",
    "followup_of",
    "duplicate_of",
    "updates",
    "updated_by",
    "supersedes",
    "repair_of",
    "repair_for",
    "quote_for",
    "estimate_for",
    "authorization_for",
    "completion_of",
    "completion_for",
    "permit_for",
    "warranty_for",
    "clearance_for",
    "possible_same_event",
    "contradicts",
    "differs_from",
}

# Types that only assert topical relatedness or point at another record. These
# are real Layer 1 links and stay visible as cross-references, but they must not
# merge findings: "relates to" is the weakest claim Layer 1 can make, and
# chaining it transitively pulls a whole document-heavy category into one
# cluster (HOA dues -> water assessment -> board minutes -> defect project),
# producing a single finding whose title and status no member supports.
CROSS_REFERENCE_RELATIONSHIP_TYPES = {
    "related_to",
    "relates_to",
    "references",
    "referenced_by",
}



def _subject_key(record: dict[str, Any]) -> str:
    """Coarse subject key used to roll atomic records into one finding.

    Layer 1 subcategory is a fine-grained topic tag — in real packages most
    subcategory values hold a single record — so it cannot be the clustering
    key on its own. Group instead by what a buyer would treat as one subject:
    the category, plus the shared location when the records name one, plus
    the evidence's role (professional finding vs seller statement vs context).
    """
    return record_bucket(record)


# Upper bound on records merged into one finding by the consolidation pass.
# Large enough that a category still reads as a handful of findings, small
# enough that a finding's title and status remain answerable from its members.
MAX_CONSOLIDATED_CLUSTER = 6


def _pack_into_capped_clusters(
    members: list[str],
    union: "_UnionFind",
    records_by_id: dict[str, dict[str, Any]],
    link,
) -> None:
    """Merge `members` up to MAX_CONSOLIDATED_CLUSTER, respecting prior unions.

    Chunking a raw id list by index does not bound cluster size: earlier passes
    may already have unioned ids that land in different chunks, so linking each
    chunk leaves them connected and the group grows back. Pack whole existing
    clusters instead, and stop a bucket once it reaches the cap.
    """
    by_root: dict[str, list[str]] = defaultdict(list)
    for value in members:
        by_root[union.find(value)].append(value)
    order = {value: index for index, value in enumerate(records_by_id)}
    clusters = sorted(by_root.values(), key=lambda group: min(order[value] for value in group))

    pending: list[str] = []
    for cluster in clusters:
        if pending and len(pending) + len(cluster) > MAX_CONSOLIDATED_CLUSTER:
            link(pending)
            pending = []
        pending.extend(cluster)
    if pending:
        link(pending)


def cluster_evidence(data: dict[str, Any]) -> list[list[dict[str, Any]]]:
    """Group Layer 1 evidence into candidate finding clusters.

    Layer 1 records are never modified or merged; this only groups references.

    Clustering is deliberately coarse. Layer 1 stores one record per atomic
    fact, so grouping on fine-grained tags leaves a buyer with dozens of
    near-duplicate "findings" — the exact problem findings are meant to fix.
    """
    records = [record for record in data.get("evidence_records", []) or [] if isinstance(record, dict)]
    records_by_id = {_text(record.get("evidence_id")): record for record in records if _text(record.get("evidence_id"))}

    union = _UnionFind()
    for evidence_id in records_by_id:
        union.add(evidence_id)

    def link(ids: Iterable[str]) -> None:
        present = [value for value in (_text(item) for item in ids) if value in records_by_id]
        for other in present[1:]:
            union.union(present[0], other)

    # 1. Explicit Layer 1 relationships, restricted to types that assert the
    #    records share a subject. Cross-reference types are skipped here and
    #    remain available to the report as links between separate findings.
    for relationship in data.get("evidence_relationships", []) or []:
        if not isinstance(relationship, dict):
            continue
        rel_type = str(relationship.get("relationship_type") or relationship.get("type") or "").strip().lower()
        if rel_type and rel_type not in LINKING_RELATIONSHIP_TYPES:
            continue
        candidates = []
        for key in ("evidence_ids", "from_evidence_id", "to_evidence_id", "source_evidence_id", "target_evidence_id"):
            value = relationship.get(key)
            if isinstance(value, list):
                candidates.extend(value)
            elif value:
                candidates.append(value)
        link(candidates)

    # 1b. Cross-reference links merge only within one section and only up to the
    #     cluster cap. A "relates to" between two records in the same category is
    #     usually a genuine grouping signal; what has to be prevented is the
    #     transitive chain across sections that pulls a whole document-heavy
    #     category into one finding. Bounding by section and by size keeps the
    #     grouping without the runaway.
    for relationship in data.get("evidence_relationships", []) or []:
        if not isinstance(relationship, dict):
            continue
        rel_type = str(relationship.get("relationship_type") or relationship.get("type") or "").strip().lower()
        if rel_type not in CROSS_REFERENCE_RELATIONSHIP_TYPES:
            continue
        candidates = []
        for key in ("evidence_ids", "from_evidence_id", "to_evidence_id", "source_evidence_id", "target_evidence_id"):
            value = relationship.get(key)
            if isinstance(value, list):
                candidates.extend(value)
            elif value:
                candidates.append(value)
        present = [_text(value) for value in candidates if _text(value) in records_by_id]
        if len(present) < 2:
            continue
        sections = {section_for_category(records_by_id[value].get("category")) for value in present}
        if len(sections) > 1:
            continue
        if len({union.find(value) for value in present}) < 2:
            continue
        combined = set()
        for value in present:
            root = union.find(value)
            combined.update(member for member in records_by_id if union.find(member) == root)
        if len(combined) <= MAX_CONSOLIDATED_CLUSTER:
            link(present)

    # 2. Records that a source difference puts in tension describe one subject.
    for item in data.get("source_differences", []) or []:
        if isinstance(item, dict) and is_material_difference(item):
            link(item.get("evidence_ids", []) or [])

    # 3. Records tied to the same repair event.
    for event in data.get("repair_events", []) or []:
        if isinstance(event, dict):
            link(event.get("related_evidence_ids", []) or [])

    # 4. Same category + same location: one place, one subject.
    place_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    placeless: list[str] = []
    for evidence_id, record in records_by_id.items():
        section = section_for_category(record.get("category"))
        place = _normalized_place(record)
        if place:
            place_groups[(section, place)].append(evidence_id)
        else:
            placeless.append(evidence_id)
    for group in place_groups.values():
        link(group)

    # 5. Remaining records: roll up by category + evidence role so a category
    #    does not fragment into one finding per atomic record. Chunked for the
    #    same reason as the consolidation pass below: a section whose records
    #    are all one role (a document-heavy category such as HOA or title is
    #    almost entirely "relevant_context") would otherwise become a single
    #    finding holding the whole section.
    role_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for evidence_id in placeless:
        record = records_by_id[evidence_id]
        role_groups[(section_for_category(record.get("category")), _subject_key(record))].append(evidence_id)
    for group in role_groups.values():
        _pack_into_capped_clusters(group, union, records_by_id, link)

    # 6. Final consolidation: if a category still holds many small clusters,
    #    merge its same-role clusters so the category reads as a handful of
    #    findings rather than a list mirroring the evidence table.
    clusters: dict[str, list[str]] = defaultdict(list)
    for evidence_id in records_by_id:
        clusters[union.find(evidence_id)].append(evidence_id)

    by_section: dict[str, list[list[str]]] = defaultdict(list)
    for members in clusters.values():
        section = section_for_category(records_by_id[members[0]].get("category"))
        by_section[section].append(members)

    for section, groups in by_section.items():
        if len(groups) <= 4:
            continue
        # Merge whole clusters, never individual records: re-pooling members
        # would undo the chunking above and rebuild one section-sized finding.
        # Clusters are appended in Layer 1 order and closed once a bucket
        # reaches the cap, so boundaries stay stable across runs.
        buckets: dict[str, list[list[str]]] = defaultdict(list)
        for members in groups:
            roles = Counter(_subject_key(records_by_id[m]) for m in members)
            buckets[roles.most_common(1)[0][0]].append(members)
        for role_clusters in buckets.values():
            _pack_into_capped_clusters(
                [value for members in role_clusters for value in members],
                union,
                records_by_id,
                link,
            )

    final: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for evidence_id, record in records_by_id.items():
        final[union.find(evidence_id)].append(record)

    ordered = sorted(
        final.values(),
        key=lambda group: min(
            list(records_by_id).index(_text(item.get("evidence_id"))) for item in group
        ),
    )
    return ordered


# --------------------------------------------------------------------------
# Finding construction
# --------------------------------------------------------------------------

def _cluster_status(
    records: list[dict[str, Any]],
    unresolved_ids: set[str],
    missing_ids: set[str],
    has_missing: bool,
) -> str:
    ids = {_text(record.get("evidence_id")) for record in records}
    material = [record for record in records if is_material_concern_record(record)]
    notable = [record for record in records if concern_tier(record) == "notable"]

    conflicted = bool(ids & unresolved_ids)
    # A missing confirmation only unsettles this finding when it attaches to
    # one of these records. `has_missing` is a section-level hint: without the
    # id check, a gap recorded anywhere in the section would relabel every
    # finding in it -- including clusters whose evidence is entirely favorable
    # or neutral, which then read as "unresolved" with nothing unresolved in
    # them.
    unconfirmed = bool(ids & missing_ids) or (has_missing and bool(material or notable))

    if material:
        # A material adverse condition stays a concern even when a
        # confirmation is missing; the missing item is surfaced separately.
        return STATUS_SIGNIFICANT
    if conflicted or unconfirmed:
        return STATUS_UNRESOLVED
    if notable:
        return STATUS_NOTABLE
    if any(is_favorable_record(record) for record in records):
        return STATUS_FAVORABLE
    return STATUS_NEUTRAL


def _cluster_title(records: list[dict[str, Any]], section_key: str) -> str:
    """Name the cluster after its dominant subject.

    Location and topic are read from the same lead record so they cannot be
    combined into a mismatched pair such as "Roof — Liens".
    """
    ranked = sorted(
        records,
        key=lambda record: (
            0 if is_material_concern_record(record) else 1 if concern_tier(record) == "notable" else 2,
            0 if is_professional(record) else 1,
        ),
    )
    lead = ranked[0]

    # Single-record cluster: the normalized fact is the clearest title, but a
    # disclosure sentence carries its own attribution and hedging, which reads
    # as a paragraph rather than a heading. Prefer the record's subject when it
    # has one and the sentence is long.
    if len(records) == 1:
        subject = humanize_token(_meaningful_subcategory(lead))
        fact = _compact(_text(lead.get("normalized_fact")))
        if fact and (not subject or len(fact) <= 60):
            clipped = fact if len(fact) <= 90 else fact[:89].rsplit(" ", 1)[0] + "\u2026"
            return clipped[0].upper() + clipped[1:]
        if subject:
            return _title_with_place(subject.title(), records, lead)

    # Prefer the shared subcategory when the cluster agrees on one.
    subcategories = Counter(
        _meaningful_subcategory(record) for record in records if _meaningful_subcategory(record)
    )
    topic = ""
    if subcategories:
        top, count = subcategories.most_common(1)[0]
        if count >= max(2, len(records) // 3):
            topic = humanize_token(top)

    # Otherwise use the lead record's own component or subcategory -- but only
    # when the lead is representative of the cluster. After consolidation a
    # cluster can span several subjects in one section, and naming it after one
    # member's subcategory produces a heading the other members contradict
    # ("Water Heater Condition" over fifteen hazard-zone records). The section
    # label is the honest name for a mixed group.
    if not topic:
        lead_subject = _meaningful_subcategory(lead)
        shared = sum(
            1 for record in records if _meaningful_subcategory(record) == lead_subject
        ) if lead_subject else 0
        if lead_subject and shared >= max(2, len(records) // 2):
            topic = humanize_token(lead_subject)
        elif len(records) == 1:
            topic = humanize_token((_lower_list(lead.get("component")) or [""])[0])
    if not topic:
        topic = SECTION_LABELS.get(section_key, "Property")

    return _title_with_place(topic.title(), records, lead, topic)


def _title_with_place(topic_title: str, records: list[dict[str, Any]], lead: dict[str, Any], topic: str = "") -> str:
    """Prefix a shared location when the whole cluster agrees on one."""
    topic = topic or topic_title
    lead_places = _lower_list(lead.get("location"))
    place = ""
    if lead_places:
        candidate = lead_places[0]
        shared = sum(1 for record in records if candidate in _lower_list(record.get("location")))
        if shared >= max(2, len(records) // 2):
            place = humanize_token(candidate)

    if place and place.lower() not in topic.lower():
        return f"{place.title()} \u2014 {topic_title}"
    return topic_title


def _cluster_summary(records: list[dict[str, Any]], status: str, signal: str, amounts: list[dict[str, Any]]) -> str:
    professional = [record for record in records if is_professional(record) and concern_tier(record) != "none"]
    documented = [record for record in records if is_documented(record) and concern_tier(record) != "none"]
    seller = [record for record in records if is_seller_report(record)]

    def facts(items: list[dict[str, Any]], limit: int = 2) -> str:
        rendered = []
        for record in items[:limit]:
            fact = _compact(_text(record.get("normalized_fact")))
            if fact:
                rendered.append(fact.rstrip("."))
        return "; ".join(rendered)

    sentences: list[str] = []
    lead = facts(professional or documented or records)
    if lead:
        sentences.append(f"{lead}.")

    if seller and (professional or documented):
        seller_fact = facts(seller, limit=1)
        if seller_fact:
            sentences.append(f"Seller disclosures state {seller_fact[0].lower() + seller_fact[1:]}.")

    if signal in {SIGNAL_QUOTED, SIGNAL_AUTHORIZED}:
        item = headline_amount(amounts)
        if item:
            amount_text = format_money(item.get("amount"), item.get("currency", "USD"))
            verb = "was quoted" if signal == SIGNAL_QUOTED else "was authorized"
            sentences.append(f"Related work {verb} at {amount_text}.")
    elif signal == SIGNAL_COMPLETED:
        sentences.append("Documents record the related work as completed.")
    elif signal == SIGNAL_RECOMMENDED:
        sentences.append("A source recommended repair for this item.")

    if status == STATUS_UNRESOLVED and len(sentences) < 3:
        sentences.append("The provided documents do not establish the current status.")

    return " ".join(sentences[:3]) or "Evidence records are grouped under this finding."


def _related_ids(items: list[dict[str, Any]], id_key: str, evidence_ids: set[str], link_keys: list[str]) -> list[str]:
    matched = []
    for item in items:
        refs: list[str] = []
        for key in link_keys:
            value = item.get(key, [])
            if isinstance(value, str):
                value = [value]
            refs.extend(_text(ref) for ref in value or [])
        if evidence_ids & set(refs):
            identifier = _text(item.get(id_key))
            if identifier:
                matched.append(identifier)
    return matched


def _finding_weight(finding: dict[str, Any]) -> float:
    weight = {
        STATUS_SIGNIFICANT: 100.0,
        STATUS_UNRESOLVED: 70.0,
        STATUS_NOTABLE: 40.0,
        STATUS_FAVORABLE: 10.0,
        STATUS_NEUTRAL: 5.0,
        STATUS_NOT_APPLICABLE: 0.0,
    }[finding["status"]]
    weight += 2.0 * finding.get("material_evidence_count", 0)
    weight += 1.0 * len(finding.get("evidence_ids", []))
    weight += {STRENGTH_STRONG: 8.0, STRENGTH_MIXED: 6.0, STRENGTH_MODERATE: 4.0, STRENGTH_LIMITED: 1.0}[finding["evidence_strength"]]
    if finding.get("amount_ids"):
        weight += 6.0
    if finding.get("repair_cost_signal") in {SIGNAL_QUOTED, SIGNAL_AUTHORIZED}:
        weight += 4.0
    if finding.get("safety_related"):
        weight += 6.0
    return weight


def build_findings(data: dict[str, Any]) -> list[dict[str, Any]]:
    differences = [item for item in data.get("source_differences", []) or [] if isinstance(item, dict)]
    missing = [item for item in data.get("missing_information", []) or [] if isinstance(item, dict)]
    repairs = [item for item in data.get("repair_events", []) or [] if isinstance(item, dict)]
    amounts = [item for item in data.get("quoted_amounts", []) or [] if isinstance(item, dict)]

    unresolved_ids = unresolved_evidence_ids(differences)
    missing_ids = missing_evidence_ids(missing)

    findings: list[dict[str, Any]] = []
    for index, cluster in enumerate(cluster_evidence(data), start=1):
        evidence_ids = {_text(record.get("evidence_id")) for record in cluster if _text(record.get("evidence_id"))}
        sections = Counter(section_for_category(record.get("category")) for record in cluster)
        primary_section = sections.most_common(1)[0][0]
        primary_category = Counter(
            str(record.get("category", "")).strip().lower() for record in cluster if _text(record.get("category"))
        ).most_common(1)[0][0]

        cluster_repairs = [item for item in repairs if evidence_ids & set(_text(ref) for ref in item.get("related_evidence_ids", []) or [])]
        cluster_amount_ids = set()
        for event in cluster_repairs:
            for ref in event.get("related_amount_ids", []) or []:
                value = _text(ref)
                if value:
                    cluster_amount_ids.add(value)
        cluster_amounts = [item for item in amounts if _text(item.get("amount_id")) in cluster_amount_ids]
        if not cluster_amounts:
            cluster_amounts = [
                item for item in amounts
                if section_for_category(item.get("category")) == primary_section
                and amount_kind(item) == "repair_quote"
                and evidence_ids
                and any(is_material_concern_record(record) for record in cluster)
            ]
        cluster_differences = [item for item in differences if evidence_ids & {_text(ref) for ref in item.get("evidence_ids", []) or []}]
        cluster_missing = [
            item for item in missing
            if (evidence_ids & {_text(ref) for ref in (item.get("referenced_by") if isinstance(item.get("referenced_by"), list) else [item.get("referenced_by")]) or []})
            or (section_for_category(item.get("category")) == primary_section and any(is_material_concern_record(record) for record in cluster))
        ]

        status = _cluster_status(cluster, unresolved_ids, missing_ids, bool(cluster_missing) and bool(cluster_differences))
        signal = repair_cost_signal(cluster, cluster_repairs, cluster_amounts, cluster_missing)
        strength = evidence_strength(cluster, cluster_differences, cluster_missing)

        finding = {
            "finding_id": f"FND-{index:03d}",
            "title": _cluster_title(cluster, primary_section),
            "primary_category": primary_category,
            "primary_section": primary_section,
            "related_categories": sorted(
                {str(record.get("category", "")).strip().lower() for record in cluster if _text(record.get("category"))}
                - {primary_category}
            ),
            "related_sections": sorted(set(sections) - {primary_section}),
            "status": status,
            "summary": "",
            "evidence_strength": strength,
            "repair_cost_signal": signal,
            "repair_cost_display": repair_signal_display(signal, cluster_amounts),
            "evidence_ids": sorted(evidence_ids, key=lambda value: (len(value), value)),
            "repair_event_ids": [_text(item.get("repair_id")) for item in cluster_repairs if _text(item.get("repair_id"))],
            "amount_ids": [_text(item.get("amount_id")) for item in cluster_amounts if _text(item.get("amount_id"))],
            "difference_ids": [_text(item.get("difference_id")) for item in cluster_differences if _text(item.get("difference_id"))],
            "missing_ids": [_text(item.get("missing_id")) for item in cluster_missing if _text(item.get("missing_id"))],
            "material_evidence_count": sum(1 for record in cluster if is_material_concern_record(record)),
            "supporting_evidence_count": len(cluster),
            "safety_related": any("safety_issue" in classification_values(record) for record in cluster),
            "source_types": sorted({statement_type(record) for record in cluster if statement_type(record)}),
        }
        finding["summary"] = _cluster_summary(cluster, status, signal, cluster_amounts)
        findings.append(finding)

    findings.sort(key=lambda item: (-_finding_weight(item), item["finding_id"]))
    return findings


def key_findings(findings: list[dict[str, Any]], minimum: int = 3, maximum: int = 8) -> list[dict[str, Any]]:
    """Select the buyer-facing first-pass findings.

    Material findings only; the count floats with what the property supports.
    """
    primary = [item for item in findings if item["status"] in {STATUS_SIGNIFICANT, STATUS_UNRESOLVED}]
    notable = [item for item in findings if item["status"] == STATUS_NOTABLE]

    selected = primary[:maximum]
    if len(selected) < maximum:
        selected += notable[: maximum - len(selected)]
    if len(selected) < minimum:
        remainder = [item for item in findings if item not in selected and item["status"] == STATUS_FAVORABLE]
        selected += remainder[: minimum - len(selected)]
    return selected[:maximum]


# --------------------------------------------------------------------------
# Category rollups
# --------------------------------------------------------------------------

def hoa_not_applicable(data: dict[str, Any]) -> bool:
    """Detect a no-HOA property across the field spellings Layer 1 may use."""
    hoa = data.get("hoa")
    if isinstance(hoa, dict):
        for key in ("hoa_exists", "applicable", "exists", "has_hoa"):
            value = hoa.get(key)
            if value is False:
                return True
            if isinstance(value, str) and value.strip().lower() in {"no", "none", "false", "not_applicable", "n/a"}:
                return True
    value = _text(_property_value(data.get("property", {}), "hoa")).lower()
    return value in {"no", "no hoa", "none", "not applicable", "n/a"}


def category_status(
    section_findings: list[dict[str, Any]],
    records: list[dict[str, Any]],
    not_applicable: bool = False,
) -> str:
    """Roll findings up to a category status.

    A category becomes Significant Concern only when the evidence is
    materially weighty — not merely because one clustered finding contains a
    concern keyword. Otherwise a thorough inspection report turns every
    system red and the report reads as alarmist.
    """
    if not_applicable:
        return STATUS_NOT_APPLICABLE
    if not section_findings and not records:
        return STATUS_NOT_APPLICABLE

    # A category can hold records while every finding citing them clusters
    # under a different primary section. Reading only the findings would then
    # report "no material concern identified" above evidence cards the model
    # itself marked as concerns. Fall back to the records so the status and the
    # cards a reader sees can never contradict each other. The same materiality
    # gate applies, so a pile of low-materiality records still reads Notable.
    if not section_findings:
        material = [record for record in records if is_material_concern_record(record)]
        if material:
            safety = any("safety_issue" in classification_values(record) for record in material)
            if safety or len(material) >= 3:
                return STATUS_SIGNIFICANT
            return STATUS_NOTABLE
        if any(concern_tier(record) == "notable" for record in records):
            return STATUS_NOTABLE
        if any(is_favorable_record(record) for record in records):
            return STATUS_FAVORABLE
        return STATUS_NEUTRAL

    significant = [item for item in section_findings if item["status"] == STATUS_SIGNIFICANT]
    if significant:
        material = sum(item.get("material_evidence_count", 0) for item in significant)
        safety = any(item.get("safety_related") for item in significant)
        priced = any(
            item.get("amount_ids") or item.get("repair_cost_signal") in {SIGNAL_QUOTED, SIGNAL_AUTHORIZED}
            for item in significant
        )
        strong = any(item["evidence_strength"] in {STRENGTH_STRONG, STRENGTH_MIXED} for item in significant)

        # Weighty enough to headline the category.
        if safety or priced or material >= 3 or (material >= 2 and strong):
            return STATUS_SIGNIFICANT
        # Real but lower-materiality observations read as Notable.
        return STATUS_NOTABLE

    statuses = {item["status"] for item in section_findings}
    if STATUS_UNRESOLVED in statuses:
        return STATUS_UNRESOLVED
    if STATUS_NOTABLE in statuses:
        return STATUS_NOTABLE
    if STATUS_FAVORABLE in statuses:
        return STATUS_FAVORABLE
    return STATUS_NEUTRAL


def elsewhere_findings(
    section_key: str,
    records: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Findings in other sections that cite this section's evidence.

    Clustering assigns a finding to one primary section by majority vote, so a
    record's own category and the section its finding landed in can differ.
    This lets a category name where its analysis actually lives.
    """
    ids = {_text(record.get("evidence_id")) for record in records if _text(record.get("evidence_id"))}
    if not ids:
        return []
    results = []
    for finding in findings:
        if finding["primary_section"] == section_key:
            continue
        shared = ids & set(finding.get("evidence_ids", []))
        if shared:
            results.append({
                "finding_id": finding["finding_id"],
                "title": finding["title"],
                "section": finding["primary_section"],
                "section_label": SECTION_LABELS.get(finding["primary_section"], "Other"),
                "shared_evidence_count": len(shared),
            })
    return results


def category_phrase(status: str, findings: list[dict[str, Any]], amounts: list[dict[str, Any]]) -> str:
    """Short explanatory phrase for an overview card."""
    if status == STATUS_NOT_APPLICABLE:
        return ""
    count = len(findings)
    if status in {STATUS_SIGNIFICANT, STATUS_NOTABLE} and count:
        return f"{count} {'finding' if count == 1 else 'findings'}"
    # A concern status with no finding of its own means the records here are
    # analyzed under a finding that clustered into another section. Say so
    # rather than falling through to "No material concern identified".
    if status in {STATUS_SIGNIFICANT, STATUS_NOTABLE}:
        return "Analyzed under a related category"
    if status == STATUS_UNRESOLVED:
        if any(item["missing_ids"] for item in findings):
            return "Confirmation not identified"
        if any(item["difference_ids"] for item in findings):
            return "Sources differ"
        return "Documentation unresolved"
    if status == STATUS_FAVORABLE:
        return f"{count} favorable {'finding' if count == 1 else 'findings'}" if count else "Favorable evidence"
    return "No material concern identified"


# --------------------------------------------------------------------------
# Open questions and cross-document differences
# --------------------------------------------------------------------------

def open_questions(data: dict[str, Any]) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    for item in data.get("missing_information", []) or []:
        if not isinstance(item, dict):
            continue
        description = _compact(_text(item.get("description")))
        if not description:
            continue
        questions.append({
            "open_question_id": _text(item.get("missing_id")),
            "kind": "missing_information",
            "section": section_for_category(item.get("category")),
            "topic": humanize_token(item.get("missing_type")) or humanize_token(item.get("category")),
            "description": description,
            "basis": _compact(_text(item.get("expectation_basis"))),
            "evidence_ids": [
                _text(ref) for ref in (
                    item.get("referenced_by") if isinstance(item.get("referenced_by"), list) else [item.get("referenced_by")]
                ) or [] if _text(ref).upper().startswith("EV-")
            ],
        })

    for item in data.get("source_differences", []) or []:
        if not isinstance(item, dict) or not is_material_difference(item):
            continue
        if _text(item.get("resolution")):
            continue
        summary = _compact(_text(item.get("summary")))
        if not summary:
            continue
        sections = {
            section_for_category(record.get("category"))
            for record in data.get("evidence_records", []) or []
            if _text(record.get("evidence_id")) in {_text(ref) for ref in item.get("evidence_ids", []) or []}
        }
        questions.append({
            "open_question_id": _text(item.get("difference_id")),
            "kind": "source_difference",
            "section": next(iter(sorted(sections)), DEFAULT_SECTION),
            "topic": humanize_token(item.get("topic")),
            "description": summary,
            "basis": _compact(_text(item.get("difference_basis"))),
            "evidence_ids": [_text(ref) for ref in item.get("evidence_ids", []) or [] if _text(ref)],
        })
    return questions


def cross_document_differences(data: dict[str, Any]) -> list[dict[str, Any]]:
    records_by_id = {
        _text(record.get("evidence_id")): record
        for record in data.get("evidence_records", []) or []
        if isinstance(record, dict) and _text(record.get("evidence_id"))
    }
    results: list[dict[str, Any]] = []
    for item in data.get("source_differences", []) or []:
        if not isinstance(item, dict) or not is_material_difference(item):
            continue
        evidence_ids = [_text(ref) for ref in item.get("evidence_ids", []) or [] if _text(ref)]
        linked = [records_by_id[value] for value in evidence_ids if value in records_by_id]
        types = {statement_type(record) for record in linked}
        material = any(is_material_concern_record(record) for record in linked)
        cross_source = len(types) > 1
        if not (material or cross_source):
            continue
        sections = sorted({section_for_category(record.get("category")) for record in linked}) or [DEFAULT_SECTION]
        results.append({
            "difference_id": _text(item.get("difference_id")),
            "topic": humanize_token(item.get("topic")) or SECTION_LABELS.get(sections[0], "Property"),
            "section": sections[0],
            "sections": sections,
            "summary": _compact(_text(item.get("summary"))),
            "difference_type": humanize_token(item.get("difference_type")),
            "temporal_context": _compact(_text(item.get("temporal_context"))),
            "basis": _compact(_text(item.get("difference_basis"))),
            "resolution": _compact(_text(item.get("resolution"))),
            "evidence_ids": evidence_ids,
        })
    return results


# --------------------------------------------------------------------------
# Property-level synthesis
# --------------------------------------------------------------------------

def _series(labels: list[str]) -> str:
    labels = [label for label in labels if label]
    if not labels:
        return ""
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return ", ".join(labels[:-1]) + f", and {labels[-1]}"


def property_synthesis(categories: list[dict[str, Any]], findings: list[dict[str, Any]]) -> str:
    """Dynamic, non-prescriptive property-level statement."""
    concern = [item["label"] for item in categories if item["status"] == STATUS_SIGNIFICANT]
    unresolved = [item["label"] for item in categories if item["status"] == STATUS_UNRESOLVED]
    notable = [item["label"] for item in categories if item["status"] == STATUS_NOTABLE]
    not_applicable = [item["label"] for item in categories if item["status"] == STATUS_NOT_APPLICABLE]

    sentences: list[str] = []
    if concern:
        sentences.append(f"The documented concerns are concentrated in {_series(concern)}.")
    if unresolved:
        sentences.append(f"{_series(unresolved)} {'contains' if len(unresolved) == 1 else 'contain'} unresolved or unconfirmed documentation.")
    if notable and not concern:
        sentences.append(f"{_series(notable)} {'has' if len(notable) == 1 else 'have'} notable but less material findings.")

    tail = []
    if notable and concern:
        tail.append(f"{_series(notable)} {'has' if len(notable) == 1 else 'have'} notable findings")
    if not_applicable:
        tail.append(f"{_series(not_applicable)} {'is' if len(not_applicable) == 1 else 'are'} not applicable")
    if tail:
        rendered = _series(tail)
        sentences.append(rendered[0].upper() + rendered[1:] + ".")

    if not sentences:
        sentences.append("The reviewed documents do not concentrate material findings in any single category.")

    material = sum(1 for item in findings if item["status"] == STATUS_SIGNIFICANT)
    total = len(findings)
    sentences.append(
        f"This analysis groups {total} {'finding' if total == 1 else 'findings'}"
        f"{f', {material} of them significant,' if material else ','} from the source evidence."
    )
    return " ".join(sentences)


# --------------------------------------------------------------------------
# Evidence display headings
# --------------------------------------------------------------------------
#
# Layer 1 writes normalized facts with source attribution baked into the
# sentence ("Home inspector described X as Y"). The buyer-facing card already
# shows Type and Reported By, so the attribution is redundant in the heading.
#
# These rules must stay DOMAIN-generic. Never encode a specific property,
# city, vendor, or a whole sentence from one disclosure package: a rule such
# as "City of Fremont solar permit revision" silently stops matching on the
# next property and leaves raw attribution in the heading. Source prefixes are
# derived from the package's own `documents` and `reported_by` values instead.

ATTRIBUTION_ACRONYMS = {
    "adu", "apn", "cc&r", "ccr", "hoa", "hvac", "mls", "nhd",
    "pto", "tds", "wdo",
}

# Generic role nouns that appear as sentence subjects in disclosure prose.
ATTRIBUTION_ROLE_NOUNS = {
    "agent", "appraiser", "buyer", "city", "county", "engineer",
    "escrow", "inspector", "lender", "listing agent", "owner", "seller",
    "surveyor", "title company",
}

# Generic nouns trailing a document title, stripped to form shorter variants.
DOCUMENT_TITLE_TAILS = {
    "advisory", "agreement", "certificate", "copy", "detail", "disclosure",
    "letter", "questionnaire", "report", "statement", "summary",
}

# Generic nouns for a *kind* of document. A package often bundles several
# sub-documents under one title ("Solar Agreement and Miscellaneous Solar
# Documents"), and Layer 1 then cites them by descriptive names of its own
# ("Solar purchase agreement", "Solar structural letter", "Solar permit copy")
# that appear in no metadata field. Matching "<topic word(s)> <document noun>"
# resolves those without naming any specific document or property.
DOCUMENT_KIND_NOUNS = {
    "addendum", "advisory", "agreement", "attachment", "authorization",
    "bid", "booklet", "certificate", "copy", "detail", "disclosure",
    "documents", "election", "estimate", "form", "forms", "invoice",
    "letter", "notation", "notice", "page", "permit", "proposal",
    "questionnaire", "quote", "receipt", "records", "remarks", "report",
    "reports", "statement", "summary", "waiver", "worksheet",
}

ATTRIBUTION_ACTIONS = {
    "answered", "certified", "classified", "classifies", "described",
    "describes", "discovered", "disclosed", "explains", "found", "identified",
    "identifies", "includes", "indicated", "indicates", "lists", "marked",
    "noted", "notes", "observed", "quotes", "recorded", "records", "report",
    "reported", "reports", "requires", "shows", "state", "stated", "states",
}

# Inspection verbs: the source performed an action rather than merely
# reporting one. Stripping the subject would strand the verb ("Did not
# inspect X" reads fine, but "Water-tested X and observed leakage" loses who
# acted), so these keep their attribution and are only sentence-cased.
INSPECTION_ACTIONS = {
    "checked", "did not find", "did not inspect", "could not inspect",
    "started", "tested", "water-tested", "water tested", "inspected",
    "measured", "opened", "operated", "ran", "verified",
}


def _humanize_source_token(value: Any) -> str:
    """Humanize a snake_case token, preserving domain acronyms."""
    words = [word for word in re.split(r"[_\-\s]+", _text(value).strip()) if word]
    if not words:
        return ""
    rendered = []
    for index, word in enumerate(words):
        lowered = word.lower()
        if lowered in ATTRIBUTION_ACRONYMS:
            rendered.append(lowered.upper())
        elif index == 0:
            rendered.append(word[0].upper() + word[1:].lower())
        else:
            rendered.append(word.lower())
    return " ".join(rendered)


def attribution_prefixes(data: dict[str, Any]) -> list[str]:
    """Source-attribution prefixes derived from this package's own metadata.

    Nothing here is hardcoded to one property: the candidates come from the
    package's document titles/types and the reported_by values it actually
    uses, plus generic real-estate role nouns.
    """
    candidates: set[str] = set(_humanize_source_token(noun) for noun in ATTRIBUTION_ROLE_NOUNS)

    for document in data.get("documents", []) or []:
        if not isinstance(document, dict):
            continue
        for key in ("title", "document_type"):
            rendered = _humanize_source_token(document.get(key)) if key == "document_type" else _compact(_text(document.get(key)))
            if not rendered:
                continue
            candidates.add(rendered)
            # Shorter variants: drop trailing generic document nouns so
            # "Home Inspection Report" also matches "Home Inspection".
            words = rendered.split()
            while len(words) > 1 and words[-1].lower() in DOCUMENT_TITLE_TAILS:
                words = words[:-1]
                candidates.add(" ".join(words))

    for record in data.get("evidence_records", []) or []:
        if isinstance(record, dict):
            rendered = _humanize_source_token(record.get("reported_by"))
            if rendered:
                candidates.add(rendered)
                # "home_inspector" also appears as "Home inspection".
                if rendered.lower().endswith(" inspector"):
                    candidates.add(rendered[: -len(" inspector")] + " inspection")

    # Layer 1 prose does not always reuse a document's exact title: a package
    # titled "Property Inspection Report" is cited as "Home inspector", and
    # "California Solar Advisory and Questionnaire" as "Solar questionnaire".
    # Pair each leading title word with the generic document nouns so those
    # short citation forms resolve without naming any specific document.
    leads = {
        candidate.split()[0]
        for candidate in list(candidates)
        if candidate and candidate.split() and candidate.split()[0][0].isupper()
    }
    modifiers = {
        "inspector", "inspection", "records", "record", "remarks", "notes",
        "summary", "page", "section", "addendum", "attachment",
        "tax summary", "work authorization",
    }
    for lead in leads:
        for tail in DOCUMENT_TITLE_TAILS | modifiers:
            candidates.add(f"{lead} {tail}")

    # Layer 1 also cites a document by an internal fragment of its title:
    # "Residential Earthquake Risk Disclosure Statement" appears as
    # "Earthquake Risk Disclosure". Add every multi-word run of each title so
    # those citation forms resolve from the package's own metadata.
    for document in data.get("documents", []) or []:
        if not isinstance(document, dict):
            continue
        title = _compact(_text(document.get("title")))
        words = title.split()
        if len(words) < 2:
            continue
        for start in range(len(words)):
            # A fragment must begin on a capitalized word to look like a
            # proper-noun citation, not an arbitrary mid-sentence slice.
            if not words[start][:1].isupper():
                continue
            for end in range(start + 2, len(words) + 1):
                fragment = " ".join(words[start:end])
                if len(fragment) >= 8:
                    candidates.add(fragment)

    # Longest first so "Listing agent" wins over "Agent".
    return sorted((value for value in candidates if value), key=len, reverse=True)


# Generic disclosure-language normalizations, applied after the source
# attribution prefix is removed. These describe how disclosure forms phrase
# awareness answers; they carry no property-specific facts.
_DISCLOSURE_REWRITES: list[tuple[str, str]] = [
    (r"^seller\s+is\s+not\s+aware\s+of\s+", "No awareness of "),
    (r"^seller\s+reported\s+no\s+awareness\s+of\s+", "No awareness of "),
    (r"^no\s+awareness\s+of\s+", "No awareness of "),
    (r"^seller\s+answered\s+no\s+to\s+awareness\s+of\s+", "No awareness of "),
    # Post-strip forms: once the "<Source> answered" frame is gone,
    # "No to awareness of X" / "Yes to awareness of X" are not sentences.
    (r"^no\s+to\s+awareness\s+of\s+", "No awareness of "),
    (r"^yes\s+to\s+awareness\s+of\s+", "Awareness of "),
    (r"^seller\s+answered\s+don'?t\s+know\s+whether\s+", "Unknown whether "),
    (r"^seller\s+answered\s+don'?t\s+know\s+for\s+", "Unknown for "),
    (r"^answered\s+don'?t\s+know\s+whether\s+", "Unknown whether "),
    (r"^answered\s+don'?t\s+know\s+for\s+", "Unknown for "),
    (r"^seller\s+answered\s+yes\s+that\s+", ""),
    (r"^seller\s+answered\s+no\s+that\s+", "Not "),
    (r"^seller\s+reported\s+the\s+existence\s+of\s+", "Existence of "),
    (r"^the\s+existence\s+of\s+", "Existence of "),
    (r"^seller\s+reported\s+awareness\s+of\s+", "Awareness of "),
    (r"^seller\s+reported\s+uncertainty\s+whether\s+", "Uncertain whether "),
    (r"^uncertainty\s+whether\s+", "Uncertain whether "),
    (r"^seller\s+reported\s+no\s+material\s+facts\s+or\s+defects\s+", "No material facts or defects "),
    (r"^did\s+not\s+inspect\s+", "Did not inspect "),
]

# Generic "<subject> <verb> <object> as <value>" reshaping.
_RESHAPE_REWRITES: list[tuple[str, str]] = [
    (r"^described\s+(.+?)\s+as\s+(.+)$", r"\1 is \2"),
    (r"^describes\s+(.+?)\s+as\s+(.+)$", r"\1 is \2"),
    (r"^classified\s+(.+?)\s+as\s+(.+)$", r"\1 classified as \2"),
    (r"^classifies\s+(.+?)\s+as\s+(.+)$", r"\1 classified as \2"),
    (r"^identifies\s+(.+?)\s+as\s+(.+)$", r"\1 identified as \2"),
    (r"^identified\s+(.+?)\s+as\s+(.+)$", r"\1 identified as \2"),
]


# "<Topic> <document noun> <reporting verb> ..." — a self-describing citation
# frame. Up to three leading topic words keeps this anchored to a document
# reference rather than matching an arbitrary sentence opening.
_GENERIC_CITATION = re.compile(
    # Optional topic words before the document noun, matched non-greedily so a
    # longer name-derived prefix (handled earlier) still wins. Lowercase-only
    # continuations keep this anchored to a document reference such as
    # "City of Oakland permit" rather than an arbitrary sentence opening.
    r"^(?:[A-Z][\w&/-]*(?:\s+[a-z][\w&/-]*){0,3}?\s+)?"
    r"(?:%s)\s+"
    r"(?:%s)\s+(?:that\s+)?"
    % (
        "|".join(sorted(DOCUMENT_KIND_NOUNS, key=len, reverse=True)),
        "|".join(sorted(ATTRIBUTION_ACTIONS, key=len, reverse=True)),
    ),
    re.IGNORECASE,
)


# "In the <document> item <N> the <source> answered ..." — an adverbial citation
# frame. Layer 1 records where a form answer lives; the document and the source
# are already shown as card tags, so the frame is redundant in the heading.
# Built from the same taxonomy vocabulary as the other frames, so it carries no
# property-specific literals.
_ADVERBIAL_CITATION = re.compile(
    r"^(?:in|per|under|on|within|according\s+to)\s+"          # locative opener
    r"(?:the\s+|a\s+|an\s+)?"
    r"[A-Za-z][\w&/'-]*(?:\s+[\w&/'-]+){0,7}?\s+"             # document name
    r"(?:%s)"                                                  # document noun
    r"(?:\s+(?:item|section|line|question|part|page|paragraph)\s+[\w.()-]+)?"
    r"(?:\s+(?:item|section)\s+\w+)?"
    r"[,:]?\s+"
    r"(?:the\s+|a\s+|an\s+)?"
    r"([\w&/'-]+(?:\s+[\w&/'-]+){0,3}?)\s+"                   # source (captured)
    r"(?:%s)\s+(?:that\s+)?"                                   # reporting verb
    % (
        "|".join(sorted(DOCUMENT_KIND_NOUNS, key=len, reverse=True)),
        "|".join(sorted(ATTRIBUTION_ACTIONS, key=len, reverse=True)),
    ),
    re.IGNORECASE,
)

# Clause boundaries at which a heading may be cut. Everything after the cut is
# still available in the card's source excerpt and notes, so nothing is lost --
# only the headline is shortened.
_CLAUSE_BREAK = re.compile(
    r"(?:;|\s+\u2014\s+|\s+--\s+"
    r"|,\s+(?:and|but|or|while|whereas|although|though|which|who|with|without"
    r"|including|noting|adding|stating|refers|answered|no\s+to|yes\s+to"
    r"|and\s+that|that\s+the|so\s+(?:its|the))\b"
    r"|\s+(?:and|but)\s+(?:also\s+)?(?:that|the\s+\w+\s+(?:states|stated|notes|noted|reported|reports))\b"
    r"|\s+(?:except|other\s+than|provided\s+that|subject\s+to)\b"
    r")",
    re.IGNORECASE,
)

# Target headline length. A heading is cut at the first clause boundary that
# leaves at least the minimum, so short facts are never truncated and long
# compound sentences lose only their trailing clauses.
_HEADING_TARGET_WORDS = 22
_HEADING_MIN_WORDS = 6

# Qualifiers that change what a heading asserts. A cut that would drop one of
# these is rejected, so shortening can never turn "no awareness of X" or
# "could not be confirmed" into an affirmative fact.
_HEDGE_MARKERS = (
    "no awareness", "not aware", "unknown", "uncertain", "did not",
    "could not", "was not", "were not", "no representation", "not confirmed",
    "not tested", "not verified", "not inspected",
)


def _hedges_in(value: str) -> set[str]:
    lowered = value.lower()
    return {marker for marker in _HEDGE_MARKERS if marker in lowered}


def _shorten_heading(heading: str) -> str:
    """Cut an over-long heading at its first clause boundary past the target.

    Only trailing clauses are dropped, and only at a punctuation or conjunction
    boundary, so the remaining text stays a grammatical statement. A cut that
    would drop a hedging qualifier is rejected outright.
    """
    if len(heading.split()) <= _HEADING_TARGET_WORDS:
        return heading

    original_hedges = _hedges_in(heading)

    fallback = ""
    for match in _CLAUSE_BREAK.finditer(heading):
        head = heading[: match.start()].rstrip(" ,;:")
        word_count = len(head.split())
        if word_count < _HEADING_MIN_WORDS:
            continue
        # Never let a cut drop a qualifier the full sentence carried.
        if original_hedges and not original_hedges.issubset(_hedges_in(head)):
            continue
        if word_count <= _HEADING_TARGET_WORDS:
            return head
        fallback = fallback or head
    return fallback or heading


def _sentence_case(value: str) -> str:
    value = value.strip()
    return value[0].upper() + value[1:] if value else value


def evidence_display_heading(
    record: dict[str, Any],
    prefixes: list[str],
    allow_shortening: bool = True,
) -> str:
    """Concise heading: drop redundant source attribution, keep the fact.

    Unknown / no-awareness statements are never turned into affirmative facts.
    Callers pass allow_shortening=False for a record whose full wording carries
    a value that another part of the analysis depends on.
    """
    heading = _compact(
        _text(record.get("normalized_fact"))
        or _text(record.get("raw_source_text"))
        or _text(record.get("evidence_id"))
    )
    if not heading:
        return ""
    # Layer 1 may carry HTML-escaped apostrophes.
    heading = heading.replace("&#x27;", "'").replace("&apos;", "'").replace("\u2019", "'")

    # Strip an adverbial "In the <document> item <N> the <source> answered ..."
    # frame first: it precedes the source, so the "<Source> <verb>" rules below
    # cannot see it. The remainder must stand alone, so a fact is never reduced
    # to a fragment.
    adverbial = _ADVERBIAL_CITATION.match(heading)
    if adverbial:
        remainder = heading[adverbial.end():].strip()
        # The remainder must stand alone, so a fact is never cut to a fragment.
        # Bare post-strip answers ("No to awareness of X") are normalized into
        # sentences by the disclosure rewrites below.
        if len(remainder.split()) >= 4:
            heading = remainder

    if prefixes:
        prefix_pattern = "|".join(re.escape(prefix) for prefix in prefixes)
        # An inspection verb describes an act, not an attribution frame:
        # keep "Home inspector water-tested ..." intact so the actor survives.
        inspection_pattern = "|".join(
            re.escape(action) for action in sorted(INSPECTION_ACTIONS, key=len, reverse=True)
        )
        if re.match(
            rf"^(?:{prefix_pattern})\s+(?:{inspection_pattern})\b",
            heading,
            flags=re.IGNORECASE,
        ):
            return _sentence_case(_compact(heading))
        action_pattern = "|".join(
            re.escape(action) for action in sorted(ATTRIBUTION_ACTIONS, key=len, reverse=True)
        )
        # Only strip an explicit "<Source> <reporting verb> [that] ..." frame.
        # A bare "<Source> ..." prefix is NOT stripped: in "Seller is aware of
        # X" the source is the sentence subject, and removing it would leave
        # the fragment "Is aware of X".
        match = re.match(
            rf"^(?:{prefix_pattern})\s+({action_pattern})\s+(?:that\s+)?(.*)$",
            heading,
            flags=re.IGNORECASE,
        )
        if match:
            action, rest = match.group(1), match.group(2)
            # Reshape rules need the reporting verb ("classifies X as Y" ->
            # "X classified as Y"), so try them before discarding it.
            reshaped = ""
            candidate = f"{action} {rest}".strip()
            for pattern, replacement in _RESHAPE_REWRITES:
                updated = re.sub(pattern, replacement, candidate, count=1, flags=re.IGNORECASE)
                if updated != candidate:
                    reshaped = updated
                    break
            heading = reshaped or rest or heading

    # Fallback: a package may bundle sub-documents that Layer 1 names itself,
    # so the citation resolves from neither a title nor reported_by. Match the
    # generic "<topic> <document noun> <verb>" shape instead — but only when
    # what follows can stand alone, so a fact is never reduced to a fragment.
    citation = _GENERIC_CITATION.match(heading)
    if citation and not re.match(
        rf"^(?:{'|'.join(re.escape(a) for a in sorted(INSPECTION_ACTIONS, key=len, reverse=True))})\b",
        heading,
        flags=re.IGNORECASE,
    ):
        remainder = heading[citation.end():].strip()
        if len(remainder.split()) >= 4:
            heading = remainder

    for pattern, replacement in _DISCLOSURE_REWRITES:
        updated = re.sub(pattern, replacement, heading, count=1, flags=re.IGNORECASE)
        if updated != heading:
            heading = updated
            break

    for pattern, replacement in _RESHAPE_REWRITES:
        updated = re.sub(pattern, replacement, heading, count=1, flags=re.IGNORECASE)
        if updated != heading:
            heading = updated
            break

    # Stripping the leading attribution can orphan a second reporting verb
    # ("checked X and reported all were low"). Drop the now-subjectless verb
    # instead of leaving a dangling clause.
    heading = re.sub(
        r"\s+and\s+(?:also\s+)?(?:reported|stated|states|noted|notes|indicated|indicates)\s+",
        " and ",
        heading,
        count=1,
        flags=re.IGNORECASE,
    )

    if not allow_shortening:
        return _sentence_case(_compact(heading))
    return _sentence_case(_compact(_shorten_heading(_compact(heading))))


# Card tone. The renderer must not re-derive this: tone is a semantic
# judgement about the record, and a duplicate rule in the renderer would
# eventually disagree with the model.
TONE_CONCERN = "concern"
TONE_ATTENTION = "attention"
TONE_FAVORABLE = "favorable"
TONE_CONTEXT = "context"
TONE_MIXED = "mixed"

TONE_LABELS = {
    TONE_CONCERN: "Issue",
    TONE_ATTENTION: "Note",
    TONE_FAVORABLE: "Favorable",
    TONE_CONTEXT: "Context",
    TONE_MIXED: "Mixed",
}


def evidence_tone(record: dict[str, Any]) -> str:
    """Map a record's concern tier to a card tone.

    `notable` gets its own tone rather than sharing `concern`. Collapsing the
    two labelled a lesser observation — an age statement, a source-flagged
    "further inspection" priority — as `Issue`, which reads as a defect the
    documents never established.
    """
    tier = concern_tier(record)
    if tier == "material":
        return TONE_CONCERN
    if tier == "notable":
        return TONE_ATTENTION
    if is_favorable_record(record):
        return TONE_FAVORABLE
    return TONE_CONTEXT


def group_tone(tones: Iterable[str]) -> str:
    """Roll per-record tones up to one group badge.

    A group holding both a concern and something favorable reads as mixed; a
    group whose strongest note is `attention` says so rather than claiming an
    issue it does not contain.
    """
    present = set(tones)
    has_concern = TONE_CONCERN in present
    has_attention = TONE_ATTENTION in present
    has_favorable = TONE_FAVORABLE in present
    if (has_concern or has_attention) and has_favorable:
        return TONE_MIXED
    if has_concern:
        return TONE_CONCERN
    if has_attention:
        return TONE_ATTENTION
    if has_favorable:
        return TONE_FAVORABLE
    return TONE_CONTEXT


def difference_cited_evidence_ids(data: dict[str, Any]) -> set[str]:
    """Evidence records a source difference rests on.

    A difference is a claim that two sources state different values, so the
    stated value must survive in the heading. Shortening is therefore suppressed
    for these records: a cut that removed the differing figure would leave the
    two headings reading as though they agreed.
    """
    ids: set[str] = set()
    for item in data.get("source_differences", []) or []:
        if not isinstance(item, dict):
            continue
        for evidence_id in item.get("evidence_ids", []) or []:
            value = _text(evidence_id)
            if value:
                ids.add(value)
    return ids


def build_evidence_display(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per-evidence presentation values, derived from Layer 1 only.

    Everything needed to draw an evidence card without making a semantic
    judgement in the renderer: heading, card tone, summary bucket, the
    repair-recommendation flag, and the report section.
    """
    prefixes = attribution_prefixes(data)
    protected = difference_cited_evidence_ids(data)
    display: dict[str, dict[str, Any]] = {}
    for record in data.get("evidence_records", []) or []:
        if not isinstance(record, dict):
            continue
        evidence_id = _text(record.get("evidence_id"))
        if not evidence_id:
            continue
        tone = evidence_tone(record)
        display[evidence_id] = {
            "heading": evidence_display_heading(
                record, prefixes, allow_shortening=evidence_id not in protected
            ),
            "tone": tone,
            "tone_label": TONE_LABELS[tone],
            "bucket": record_bucket(record),
            "repair_recommended": has_repair_recommendation(record),
            "section": section_for_category(record.get("category")),
            "concern_tier": concern_tier(record),
        }
    return display


def build_amount_display(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per-amount presentation values: what kind of money each figure is.

    Keeps a repair quote, a historical system cost, a loan amount, and a tax
    visibly distinct so nothing implies they are all current buyer costs.
    """
    display: dict[str, dict[str, Any]] = {}
    for item in data.get("quoted_amounts", []) or []:
        if not isinstance(item, dict):
            continue
        amount_id = _text(item.get("amount_id"))
        if not amount_id:
            continue
        display[amount_id] = {
            "kind": amount_kind(item),
            "kind_label": amount_kind_label(item),
            "is_itemized": is_itemized_amount(item),
            "section": section_for_category(item.get("category")),
        }
    return display


def build_section_index() -> dict[str, Any]:
    """The fixed report taxonomy, emitted so consumers need not restate it.

    Section order, labels, and the Layer 1 category mapping belong to the
    skill rather than to any one package.
    """
    return {
        "order": list(SECTION_ORDER),
        "labels": dict(SECTION_LABELS),
        "physical": sorted(PHYSICAL_SECTIONS),
        "category_to_section": dict(CATEGORY_TO_SECTION),
    }


# --------------------------------------------------------------------------
# Full analysis assembly
# --------------------------------------------------------------------------

def build_analysis(data: dict[str, Any], generated_at: str = "") -> dict[str, Any]:
    # Must run before any classification: masking source-attribution names
    # depends on the package metadata, and every concern_tier call reads it.
    register_source_names(data)
    findings = build_findings(data)
    findings_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in findings:
        findings_by_section[finding["primary_section"]].append(finding)

    records_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in data.get("evidence_records", []) or []:
        if isinstance(record, dict):
            records_by_section[section_for_category(record.get("category"))].append(record)

    amounts_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in data.get("quoted_amounts", []) or []:
        if isinstance(item, dict):
            amounts_by_section[section_for_category(item.get("category"))].append(item)

    na_hoa = hoa_not_applicable(data)
    categories: list[dict[str, Any]] = []
    for section_key in SECTION_ORDER:
        section_findings = findings_by_section.get(section_key, [])
        section_records = records_by_section.get(section_key, [])
        section_amounts = amounts_by_section.get(section_key, [])
        if not section_findings and not section_records and not (section_key == "hoa" and na_hoa):
            continue
        not_applicable = section_key == "hoa" and na_hoa and not section_findings
        status = category_status(section_findings, section_records, not_applicable)
        signal = SIGNAL_NOT_APPLICABLE if not_applicable else repair_cost_signal(
            section_records,
            [],
            section_amounts,
            [item for item in data.get("missing_information", []) or [] if isinstance(item, dict) and section_for_category(item.get("category")) == section_key],
        )
        categories.append({
            "key": section_key,
            "label": SECTION_LABELS[section_key],
            "status": status,
            "finding_count": len(section_findings),
            "supporting_evidence_count": len(section_records),
            "phrase": "No HOA indicated" if not_applicable else category_phrase(status, section_findings, section_amounts),
            "repair_cost_signal": signal,
            "repair_cost_display": repair_signal_display(signal, section_amounts) if signal != SIGNAL_NOT_APPLICABLE else "Not applicable",
            "evidence_strength": evidence_strength(section_records) if section_records else STRENGTH_LIMITED,
            "finding_ids": [item["finding_id"] for item in section_findings],
            # Findings elsewhere that cite this category's records. When a
            # category has records but no finding of its own, this is where its
            # analysis actually lives, and the report must be able to point
            # the reader there instead of looking empty.
            "analyzed_in": elsewhere_findings(section_key, section_records, findings),
            "headline_amount": headline_amount(section_amounts),
        })

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at,
        "source_schema_version": _text(data.get("schema_version")),
        "property": data.get("property", {}),
        "counts": {
            "documents": len(data.get("documents", []) or []),
            "evidence_records": len(data.get("evidence_records", []) or []),
            "findings": len(findings),
            "quoted_amounts": len(data.get("quoted_amounts", []) or []),
            "repair_events": len(data.get("repair_events", []) or []),
        },
        "property_synthesis": property_synthesis(categories, findings),
        "findings": findings,
        "key_finding_ids": [item["finding_id"] for item in key_findings(findings)],
        "categories": categories,
        "evidence_display": build_evidence_display(data),
        "amount_display": build_amount_display(data),
        "section_index": build_section_index(),
        "open_questions": open_questions(data),
        "cross_document_differences": cross_document_differences(data),
    }
