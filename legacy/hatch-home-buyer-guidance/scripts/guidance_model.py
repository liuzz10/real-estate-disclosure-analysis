"""Layer 3 metrics semantics: every judgement this layer makes lives here.

Layer 3 is the first layer allowed to score. Layers 1 and 2 are forbidden from
assigning risk levels because their job is to say what the documents contain;
comparing one package against others is a different question and it needs a
number. That responsibility is confined to this module: the extractor calls it,
the renderer only reads what it produced.

Two axes are kept separate and are never averaged into one figure:

  condition   - what the documents record about the state of the property
  disclosure  - how well documented that section is

They answer different questions and can disagree. A section nobody inspected
scores well on condition simply because no problem was written down, which is
exactly the false signal a single blended number would hide. Reporting both
side by side forces the reader to see that an unexamined section is not a
sound one.
"""

from __future__ import annotations

import re
from typing import Any

SCHEMA_VERSION = "3.0"

# --------------------------------------------------------------------------
# Applicability
#
# A section that does not apply to a property must not be scored as a gap. A
# condominium unit has no private roof to inspect and a house without solar has
# no solar paperwork to be missing; deducting for either would rank a complete
# package below an incomplete one.
#
# Applicability has three states, not two. "Documents establish the feature is
# absent" and "no document mentions it either way" are different situations and
# only the first is a confirmed non-applicability.
# --------------------------------------------------------------------------

APPLIES = "applies"
NOT_APPLICABLE = "not_applicable"
UNDETERMINED = "undetermined"

# Sections that exist in every dwelling. Absence of evidence here is a
# documentation gap, never a non-applicability: every house has a structure, a
# roof over it, water going in and waste going out.
UNIVERSAL_SECTIONS = {
    "structure_foundation",
    "roof_attic",
    "exterior_site_drainage",
    "water_moisture",
    "plumbing",
    "electrical",
    "interior_appliances",
    "safety_compliance",
}

# Sections whose subject may genuinely not exist at a property. Silence here is
# reported as undetermined rather than scored as a gap.
CONDITIONAL_SECTIONS = {
    "solar",
    "hoa",
    "hvac",
    "water_heater",
    "permits_renovations",
}

# Sections that describe the paperwork around a transaction rather than the
# dwelling. They carry no condition axis: a title report cannot be in poor
# repair, so scoring its condition would invent a signal.
RECORD_ONLY_SECTIONS = {
    "title_liens_taxes",
    "hazards_environmental",
    "property_identity_mls",
    "other",
}


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


# Conditional sections whose subject a disclosure form asks about by name. When a
# form asks "does the property have X" and the answer is no, the package has
# addressed X's existence rather than left it unexamined -- which is a different
# situation from a form that never asks.
#
# The subject names are the generic vocabulary Layer 1 uses for the thing itself,
# matched against the subcategory and the normalized fact.
SUBJECT_EXISTENCE_TERMS: dict[str, tuple[str, ...]] = {
    "solar": ("solar", "photovoltaic"),
    "hvac": ("hvac", "air conditioning", "heating", "cooling"),
    "water_heater": ("water heater",),
    # HOA is deliberately absent. Whether an association exists is established by
    # the presence of governing documents and an assessment, not by a single form
    # answer, and an over-eager match here read "no preliminary list of defects
    # exists" as "no association exists".
}


def _states_subject_absent(section_key: str, records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A record in which a source addressed whether the subject exists, and said no.

    Reads Layer 1's `subject_existence`, which is the extractor's own reading of
    whether a source spoke to the feature existing. The value is named
    `reported_absent` rather than `absent` because it transcribes a statement: a
    seller answering "no" reports the limit of their knowledge, not a professional
    confirmation, and the reason string carries that caveat to the reader.

    A subcategory-shape fallback covers schema 1.1 files. That fallback is
    guesswork and has been wrong: matching the word "exists" in the fact text once
    read "no preliminary list of defects exists" as "no association exists",
    turning a property with a monthly assessment and forty-five HOA records into a
    property with no HOA. It is therefore restricted to subcategories that name the
    subject and say the record is about its existence.

    A section is never read as absent while another record in it reports the
    subject present. A section is broader than any one feature inside it: an
    inspector recording "cooling system: none" is answering for the cooling half
    of HVAC, not for the furnace the same report describes and examines. Taking
    the first `reported_absent` record as decisive discarded a section holding ten
    professional records, scored it on neither axis, and contradicted the Layer 2
    status the reader has in front of them.
    """
    present = [
        record
        for record in records
        if _text(record.get("subject_existence")).lower() == "reported_present"
    ]
    if present:
        return None

    for record in records:
        existence = _text(record.get("subject_existence")).lower()
        if existence == "reported_absent":
            return record
        if existence in {"reported_present", "not_addressed"}:
            continue

        # No subject_existence recorded: fall back to the subcategory shape.
        terms = SUBJECT_EXISTENCE_TERMS.get(section_key)
        if not terms:
            continue
        if _text(record.get("claim_response")).lower() != "no":
            continue
        subcategory = _text(record.get("subcategory")).replace("_", " ").lower()
        if not any(word in subcategory for word in ("existence", "presence")):
            continue
        if any(term in subcategory for term in terms):
            return record
    return None


def section_applicability(
    section_key: str,
    category: dict[str, Any] | None,
    evidence_count: int,
    records: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Whether a section applies, and the reason, from Layer 2 output only.

    Returns (state, reason). The reason is carried into the artifact so a reader
    can audit why a section was or was not scored.
    """
    status = _text((category or {}).get("status"))

    # Layer 2 already decided the category does not apply to this property.
    if status == "not_applicable":
        return NOT_APPLICABLE, "Layer 2 marked this category not applicable to the property."

    # A conditional section whose subject a form addressed and reported absent.
    # Checked before the evidence count, because records that discuss a feature
    # belonging to another unit still count as evidence assigned to the section
    # and would otherwise make an absent feature look examinable.
    if section_key in CONDITIONAL_SECTIONS:
        absent = _states_subject_absent(section_key, records or [])
        if absent is not None:
            return (
                NOT_APPLICABLE,
                "A disclosure form asked whether this feature exists and the answer was no "
                f"({_text(absent.get('evidence_id')) or 'see package'}), so there is nothing "
                "here to examine. This reports what the form states; it is not a professional "
                "confirmation of absence.",
            )

    if evidence_count > 0:
        return APPLIES, "The package contains evidence assigned to this section."

    if section_key in UNIVERSAL_SECTIONS:
        return APPLIES, "Every dwelling has this component, so silence is a documentation gap."

    if section_key in CONDITIONAL_SECTIONS:
        return (
            UNDETERMINED,
            "No evidence either way; the documents do not establish whether this applies.",
        )

    return UNDETERMINED, "No evidence assigned to this section."


def scores_condition(section_key: str) -> bool:
    """Whether a condition score is meaningful for this section."""
    return section_key not in RECORD_ONLY_SECTIONS


# --------------------------------------------------------------------------
# Evidence classification
#
# Layer 2 already published its judgement per record in evidence_display. This
# module reads those values and never re-derives them: a second opinion here
# would eventually disagree with the report the reader is looking at.
# --------------------------------------------------------------------------

PROFESSIONAL_STATEMENT_TYPES = {
    "inspector_observation",
    "specialist_observation",
    "professional_opinion",
    "permit_record",
}

# A seller answering "no" records the limit of the seller's knowledge, which is
# not a professional finding of absence. Layer 1 carries this distinction and
# the disclosure axis has to preserve it, or a package of nothing but seller
# checkboxes would look as well documented as one with an inspection.
SELLER_STATEMENT_TYPES = {"seller_report"}


def is_professional_record(record: dict[str, Any]) -> bool:
    return _text(record.get("statement_type")) in PROFESSIONAL_STATEMENT_TYPES


def is_seller_record(record: dict[str, Any]) -> bool:
    return _text(record.get("statement_type")) in SELLER_STATEMENT_TYPES


def is_low_confidence_record(record: dict[str, Any]) -> bool:
    """Extraction confidence, not source credibility.

    A low-confidence record means Layer 1 could not read the document cleanly,
    which is a documentation problem rather than a property problem.
    """
    return _text(record.get("extraction_confidence")).lower() == "low"


def is_uncertain_record(record: dict[str, Any]) -> bool:
    """The source itself hedged, e.g. a form the inspector could not confirm."""
    return _text(record.get("claim_certainty")).lower() in {"uncertain", "unknown"}


# --------------------------------------------------------------------------
# Examination coverage
#
# A section can accumulate professional records that discuss it without any of
# them examining it. A roof described only by a reserve study and an inspector's
# "this was not inspected, no representations are made" limitation would
# otherwise score well on disclosure, because those records are professional and
# numerous. Someone writing about a component is not someone examining it, and
# left unmeasured this rewards a package for declining to inspect.
#
# The test needs two conditions together, because subcategory wording alone is
# ambiguous: an HOA's pet_restrictions and a title report's
# affordable_housing_restriction are restrictions on the owner, not limits on an
# inspection. Only the party performing an inspection can declare its limits, so
# requiring a professional statement type separates the two cleanly.
# --------------------------------------------------------------------------

# Layer 1 inspection_status values that mean a professional did not fully examine
# the subject. Read from the field rather than inferred: on one package a
# subcategory-pattern test disagreed with inspection_status on nineteen of
# twenty-four records, missing sixteen limitations and inventing three.
NOT_FULLY_EXAMINED_STATUSES = {
    "not_inspected",
    "not_tested",
    "inaccessible",
    "partially_inspected",
}

# Statuses that mean the subject was examined and the record reports the result.
EXAMINED_STATUSES = {"inspected"}

# Kept only as a fallback for schema 1.1 files, which carry no usable
# inspection_status on every record. Matching a subcategory's shape is guesswork:
# "wdo_report_scope" ends in _scope but Layer 1 marked that record "inspected".
_LIMITATION_SUBCATEGORY = re.compile(
    r"(?:^|_)inspection_limitations?(?:$|_)"
    r"|_limitations?$"
    r"|_scope_exclusions?$"
    r"|_scope$"
    r"|(?:^|_)not_inspected(?:$|_)"
    r"|(?:^|_)inaccessible(?:$|_)",
    re.IGNORECASE,
)


def inspection_status(record: dict[str, Any]) -> str:
    return _text(record.get("inspection_status")).lower()


def is_inspection_limitation_record(record: dict[str, Any]) -> bool:
    """A professional record whose subject was not fully examined.

    Reads Layer 1's inspection_status, which is the extractor's own reading of
    what the report said about coverage. The subcategory pattern is used only when
    a record carries no status, so a schema 1.1 file still produces metrics.
    """
    if not is_professional_record(record):
        return False
    status = inspection_status(record)
    if status in NOT_FULLY_EXAMINED_STATUSES:
        return True
    if status in EXAMINED_STATUSES or status == "not_applicable":
        return False
    return bool(_LIMITATION_SUBCATEGORY.search(_text(record.get("subcategory"))))


EXAMINED = "examined"
PARTIALLY_EXAMINED = "partially_examined"
DOCUMENTED_ONLY = "documented_only"
NOT_EXAMINED = "not_examined"

EXAMINATION_LABELS = {
    EXAMINED: "Examined by a professional",
    PARTIALLY_EXAMINED: "Examined, with stated limits",
    DOCUMENTED_ONLY: "Written about, not examined",
    NOT_EXAMINED: "No professional examination",
}


def examination_coverage(
    evidence_count: int,
    professional_count: int,
    limitation_count: int,
) -> tuple[str, str]:
    """How far a professional actually examined this section.

    Reported as a state alongside the scores so a reader sees "not examined"
    stated plainly rather than having to infer it from a number.
    """
    if evidence_count == 0 or professional_count == 0:
        return NOT_EXAMINED, EXAMINATION_LABELS[NOT_EXAMINED]
    if limitation_count >= professional_count:
        # Every professional record is a statement of what was not covered.
        return DOCUMENTED_ONLY, EXAMINATION_LABELS[DOCUMENTED_ONLY]
    if limitation_count > 0:
        return PARTIALLY_EXAMINED, EXAMINATION_LABELS[PARTIALLY_EXAMINED]
    return EXAMINED, EXAMINATION_LABELS[EXAMINED]


# --------------------------------------------------------------------------
# Expected inspection coverage
#
# Counting only the limitations a report happens to state leaves a silent gap
# invisible: a roof described by nothing but a materials list and a "not
# inspected" note scored well, because two limitation statements deduct little
# while five unexamined components deduct nothing at all. Worse, an inspector who
# simply omits the sentence "this was not inspected" would score higher than one
# who states it, so the metric rewarded saying less.
#
# Measuring coverage needs a denominator: the components a reader would expect a
# section to address. The list below supplies it.
#
# IMPORTANT -- these are NOT statutory requirements. California mandates
# disclosure documents (Civil Code 1102 for the TDS, 4525 and 4528 for HOA
# documents, 1103 for natural hazards, 5551 for elevated elements), but it does
# not prescribe what a home inspection must cover, and a seller is under no
# obligation to provide an inspection report at all. This list reflects ordinary
# industry inspection scope (the CREIA / ASHI standards of practice), so a low
# coverage figure means "less was examined than a buyer would usually see", never
# "this package is non-compliant".
#
# Component keys are generic domain vocabulary aligned to the Layer 2 section
# taxonomy. They are deliberately more granular than that taxonomy: the point is
# to see inside a section. No key may name a product, brand, vendor, or any
# wording lifted from one package.
# --------------------------------------------------------------------------

# Where a section's evidence is expected to come from. A condominium roof is not
# absent -- it exists and its condition still reaches the buyer through reserve
# funding and special assessments -- but it is association property and a unit
# inspection does not cover it. Recording the expected source keeps that
# distinction instead of excluding the section from comparison, which would hide
# a real cost exposure from the reader.
SOURCE_UNIT_INSPECTION = "unit_inspection"
SOURCE_ASSOCIATION_RECORDS = "association_records"

SOURCE_LABELS = {
    SOURCE_UNIT_INSPECTION: "A home or specialist inspection of the dwelling",
    SOURCE_ASSOCIATION_RECORDS: "Association records: reserve study, maintenance history, or an elevated-elements report",
}

# Property types that hold their envelope in common. Normalized by
# normalize_property_type() before use.
ATTACHED_OWNERSHIP_TYPES = {"condominium", "townhouse", "cooperative"}

EXPECTED_COVERAGE: dict[str, list[str]] = {
    "structure_foundation": [
        "foundation_type",
        "foundation_condition",
        "framing",
        "slab_or_crawlspace",
        "settlement_or_movement",
    ],
    "roof_attic": [
        "roof_covering_condition",
        "roof_drainage",
        "flashing_and_penetrations",
        "roof_structure",
        "attic_ventilation",
        "attic_insulation",
    ],
    "exterior_site_drainage": [
        "wall_cladding",
        "trim_and_soffit",
        "windows_and_doors_exterior",
        "walkways_and_driveway",
        "site_grading_and_drainage",
        "decks_balconies_stairs",
    ],
    "water_moisture": [
        "active_leak_evidence",
        "past_water_intrusion",
        "moisture_staining",
        "wet_area_waterproofing",
        "mold_or_fungal_growth",
    ],
    "plumbing": [
        "supply_piping",
        "drain_waste_vent",
        "water_pressure_or_flow",
        "main_shutoff",
        "fixtures",
        "gas_supply",
    ],
    "electrical": [
        "service_and_capacity",
        "main_panel",
        "branch_wiring",
        "receptacles_and_switches",
        "gfci_protection",
        "afci_protection",
        "grounding_and_bonding",
    ],
    "hvac": [
        "heating_equipment",
        "cooling_equipment",
        "distribution_and_ducts",
        "thermostat_operation",
        "combustion_venting",
        "filter_and_service_history",
    ],
    "water_heater": [
        "unit_identification",
        "operation",
        "venting",
        "seismic_strapping",
        "tpr_valve_and_relief",
        "connections_and_leakage",
    ],
    "interior_appliances": [
        "floors_walls_ceilings",
        "interior_doors_and_windows",
        "kitchen_appliances",
        "laundry_connections",
        "garage_and_openers",
        "stairs_and_railings",
    ],
    "wdo_pest": [
        "subterranean_termites",
        "drywood_termites",
        "fungus_or_dryrot",
        "other_findings",
        "further_inspection_recommended",
    ],
    "solar": [
        "system_presence_and_size",
        "ownership_or_financing",
        "inverter_and_metering",
        "roof_attachment",
        "production_or_warranty",
    ],
    "safety_compliance": [
        "smoke_alarms",
        "carbon_monoxide_alarms",
        "water_heater_compliance",
        "garage_living_separation",
        "guardrails_and_glazing",
        "water_conserving_fixtures",
    ],
}


def normalize_property_type(value: Any) -> str:
    """Reduce a free-text property type to a comparison key.

    Layer 1 records the type as the source words it, which for one package read
    "Condominium (townhouse-style), Unit No. 18 in Building 604, ...". Comparing
    on that string gives every property its own cohort of one, so the type is
    reduced to a generic key here. Order matters: the most specific ownership
    form wins, and "townhouse-style condominium" is a condominium.
    """
    text = _text(value).lower()
    if not text:
        return ""
    if "cooperative" in text or "co-op" in text:
        return "cooperative"
    if "condominium" in text or "condo" in text:
        return "condominium"
    if "townhouse" in text or "townhome" in text or "row house" in text:
        return "townhouse"
    if "duplex" in text or "triplex" in text or "fourplex" in text or "multi" in text:
        return "multi_family"
    if "manufactured" in text or "mobile" in text:
        return "manufactured"
    if "single" in text or "detached" in text or "sfr" in text or "sfh" in text:
        return "single_family"
    return "other"


def expected_source(section_key: str, property_type: str) -> tuple[str, str]:
    """Where this section's examination is expected to come from.

    For an attached dwelling the envelope is association property, so the roof
    and the exterior are documented by association records rather than by a unit
    inspection. The section still counts: its condition reaches the buyer through
    reserve funding, which is exactly why it must not be dropped from comparison.
    """
    envelope_sections = {"roof_attic", "exterior_site_drainage"}
    if section_key in envelope_sections and normalize_property_type(property_type) in ATTACHED_OWNERSHIP_TYPES:
        return SOURCE_ASSOCIATION_RECORDS, SOURCE_LABELS[SOURCE_ASSOCIATION_RECORDS]
    return SOURCE_UNIT_INSPECTION, SOURCE_LABELS[SOURCE_UNIT_INSPECTION]


def expected_components(section_key: str) -> list[str]:
    """The components a reader would expect this section to address."""
    return list(EXPECTED_COVERAGE.get(section_key, []))


# Generic vocabulary that indicates a component was addressed. Matched against
# the Layer 1 subcategory and normalized fact. These are domain words, not
# wording copied from any package: a term appears here only if it would be used
# by any inspector describing that component.
COMPONENT_TERMS: dict[str, tuple[str, ...]] = {
    # structure_foundation
    "foundation_type": ("foundation", "slab on grade", "raised", "pier", "stem wall"),
    "foundation_condition": ("foundation", "footing", "concrete condition"),
    "framing": ("framing", "truss", "joist", "stud", "rafter", "beam"),
    "slab_or_crawlspace": ("slab", "crawlspace", "crawl space", "under floor"),
    "settlement_or_movement": ("settle", "movement", "crack", "heave", "slippage"),
    # roof_attic
    "roof_covering_condition": ("roof covering", "shingle", "membrane", "tile roof", "comp roof", "roof condition"),
    "roof_drainage": ("gutter", "downspout", "roof drain", "scupper"),
    "flashing_and_penetrations": ("flashing", "penetration", "vent stack", "chimney flash"),
    "roof_structure": ("roof structure", "sheathing", "truss", "rafter", "decking"),
    "attic_ventilation": ("attic ventilation", "ventilation type", "roof vent", "soffit vent", "ridge vent"),
    "attic_insulation": ("insulation", "batt", "blown", "r-value"),
    # exterior_site_drainage
    "wall_cladding": ("siding", "stucco", "cladding", "exterior wall", "masonry veneer"),
    "trim_and_soffit": ("trim", "soffit", "fascia", "eave", "overhang"),
    "windows_and_doors_exterior": ("exterior door", "window", "sliding door", "glazing"),
    "walkways_and_driveway": ("walkway", "driveway", "patio", "paving", "hardscape"),
    "site_grading_and_drainage": ("grading", "drainage", "swale", "surface water", "site drain"),
    "decks_balconies_stairs": ("deck", "balcony", "stair", "railing", "elevated element"),
    # water_moisture
    "active_leak_evidence": ("active leak", "leaking", "current leak", "dripping"),
    "past_water_intrusion": ("water intrusion", "past leak", "prior leak", "previous water"),
    "moisture_staining": ("stain", "moisture", "discolor", "efflorescence"),
    "wet_area_waterproofing": ("waterproofing", "shower pan", "water test", "membrane", "caulk"),
    "mold_or_fungal_growth": ("mold", "mildew", "fungus", "spore"),
    # plumbing
    "supply_piping": ("water supply", "supply pip", "distribution material", "copper", "pex", "galvanized"),
    "drain_waste_vent": ("drain", "waste", "vent system", "dwv", "abs", "sewer lateral"),
    "water_pressure_or_flow": ("water pressure", "flow", "psi", "functional flow"),
    "main_shutoff": ("shut-off", "shutoff", "shut off", "main valve"),
    "fixtures": ("fixture", "sink", "toilet", "bathtub", "shower", "faucet"),
    "gas_supply": ("gas supply", "gas meter", "gas shut", "fuel storage", "propane"),
    # electrical
    "service_and_capacity": ("service conductor", "service entrance", "amp", "service capacity"),
    "main_panel": ("panel", "breaker", "sub panel", "subpanel", "load center"),
    "branch_wiring": ("wiring", "conductor", "romex", "conduit", "circuit"),
    "receptacles_and_switches": ("receptacle", "outlet", "switch", "lighting fixture"),
    "gfci_protection": ("gfci", "ground fault"),
    "afci_protection": ("afci", "arc fault"),
    "grounding_and_bonding": ("ground", "bonding", "grounding electrode"),
    # hvac
    "heating_equipment": ("furnace", "heating equipment", "heat pump", "boiler", "heat type"),
    "cooling_equipment": ("air condition", "cooling equipment", "condenser", "evaporator", "ac unit"),
    "distribution_and_ducts": ("duct", "distribution", "register", "plenum", "air handler"),
    "thermostat_operation": ("thermostat",),
    "combustion_venting": ("flue", "combustion", "vent connector", "draft"),
    "filter_and_service_history": ("filter", "service", "maintenance record", "tune"),
    # water_heater
    "unit_identification": ("water heater", "manufacturer", "tankless", "capacity", "gallon"),
    "operation": ("operated", "heated water", "produce hot", "functional"),
    "venting": ("flue", "vent", "exhaust", "combustion air"),
    "seismic_strapping": ("strap", "brace", "seismic", "anchor"),
    "tpr_valve_and_relief": ("tpr", "relief valve", "temperature and pressure", "discharge"),
    "connections_and_leakage": ("connection", "leak", "drip", "corrosion", "pan"),
    # interior_appliances
    "floors_walls_ceilings": ("floor covering", "wall material", "ceiling material", "drywall", "laminate", "carpet", "tile"),
    "interior_doors_and_windows": ("interior door", "window", "operate each window", "screen"),
    "kitchen_appliances": ("kitchen", "range", "oven", "dishwasher", "disposal", "range hood", "refrigerator", "cooktop"),
    "laundry_connections": ("laundry", "washer", "dryer", "hookup"),
    "garage_and_openers": ("garage door", "opener", "garage slab", "garage wall"),
    "stairs_and_railings": ("stair", "railing", "handrail", "guardrail", "banister"),
    # wdo_pest
    "subterranean_termites": ("subterranean termite",),
    "drywood_termites": ("drywood termite", "drywork termite"),
    "fungus_or_dryrot": ("fungus", "dryrot", "dry rot", "decay"),
    "other_findings": ("other finding", "excessive moisture", "earth to wood", "cellulose debris"),
    "further_inspection_recommended": ("further inspection", "supplemental inspection", "complete inspection"),
    # solar
    "system_presence_and_size": ("solar", "photovoltaic", "pv system", "panel", "kw"),
    "ownership_or_financing": ("lease", "ppa", "power purchase", "owned outright", "financ", "loan"),
    "inverter_and_metering": ("inverter", "meter", "net metering", "monitoring"),
    "roof_attachment": ("attachment", "mount", "penetration", "conduit", "racking"),
    "production_or_warranty": ("production", "output", "warranty", "guarantee"),
    # safety_compliance
    "smoke_alarms": ("smoke alarm", "smoke detector"),
    "carbon_monoxide_alarms": ("carbon monoxide", "co detector", "co alarm"),
    "water_heater_compliance": ("water heater", "statement of compliance", "strap", "brace"),
    "garage_living_separation": ("garage to living", "separation", "fire rated door", "self clos"),
    "guardrails_and_glazing": ("guardrail", "railing", "tempered", "safety glazing", "glass"),
    "water_conserving_fixtures": ("water-conserving", "water conserving", "non-compliant plumbing", "1101.3"),
}


def _record_haystack(record: dict[str, Any]) -> str:
    return " ".join([
        _text(record.get("subcategory")),
        _text(record.get("component")),
        _text(record.get("normalized_fact")),
        _text(record.get("raw_source_text")),
    ]).replace("_", " ").lower()


def covered_components(
    section_key: str,
    records: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    """Which expected components a professional record actually examined.

    A record counts only when Layer 1 marked it `inspected`. Mentioning a
    component is not examining it: "the panel cover was not removed", "the buyer
    should have the panel evaluated", and "the reserve study lists the panel for
    replacement" all name the panel while establishing nothing about its
    condition, and a term match alone accepted all three.

    Returns (covered, not_covered).
    """
    expected = expected_components(section_key)
    if not expected:
        return [], []

    examining = [
        record
        for record in records
        if is_professional_record(record) and _record_examined(record)
    ]
    haystacks = [_record_haystack(record) for record in examining]

    covered: list[str] = []
    for component in expected:
        terms = COMPONENT_TERMS.get(component, ())
        if any(term in haystack for haystack in haystacks for term in terms):
            covered.append(component)
    not_covered = [item for item in expected if item not in covered]
    return covered, not_covered


def _record_examined(record: dict[str, Any]) -> bool:
    """Whether this record reports the result of an examination.

    `partially_inspected` counts: the record does report what was seen, and its
    incompleteness is already deducted as an inspection limitation. Treating it as
    no coverage at all would deduct the same gap twice.
    """
    status = inspection_status(record)
    if status in {"inspected", "partially_inspected"}:
        return True
    if status in {"not_inspected", "not_tested", "inaccessible", "not_applicable"}:
        return False
    # No status recorded: fall back to the older test so a schema 1.1 file still
    # produces coverage figures.
    return not _LIMITATION_SUBCATEGORY.search(_text(record.get("subcategory")))


# --------------------------------------------------------------------------
# Key factors
#
# A continuous quantity the documents state outright, kept apart from the two
# scored axes. Remaining useful life is measured in years by the source, so it is
# reported in years and compared directly. Converting it to a 0-100 score would
# add a layer of our own judgement to a figure the study already quantified.
#
# Cost appears here only as a weight. A large roof plane represents more of the
# assembly than a trash-enclosure roof does, and replacement cost is the only
# proxy for relative scale the documents provide -- there is no area figure. The
# dollar amounts stay in the component detail for audit and are never surfaced as
# a buyer-facing conclusion, because an amount presented to a buyer reads as their
# liability and would require an assessment assumption this project does not make.
# --------------------------------------------------------------------------

# "<Component> - Replace with a 25-year useful life, 15 years remaining and a
# cost of $555,000". Layer 1 normalizes the reserve study's tabular rows into
# this shape, so the numbers are parsed from its normalized text rather than from
# raw column positions.
_RESERVE_COMPONENT = re.compile(
    r"(?P<name>[A-Za-z][\w&'./\- ]*?)\s*[-\u2013]\s*"
    r"(?:Replace|Replacement|Repair|Resurface|Refurbish|Rebuild|Paint|Seal)\b[^.;]*?"
    r"with\s+a\s+(?P<life>\d+)\s*[-\u2013]?\s*year\s+useful\s+life\s*,?\s*"
    r"(?P<remaining>\d+)\s+years?\s+remaining"
    r"(?:[^.;]*?\$\s*(?P<cost>[\d,]+))?",
    re.IGNORECASE,
)

# Leading connectives Layer 1 uses when it joins reserve rows into one sentence.
# The name is the tail of the match, so the lead is stripped greedily: a
# non-greedy strip leaves "reserve study component list includes Comp Shingle
# Roof" instead of "Comp Shingle Roof".
_NAME_LEAD = re.compile(
    r"^.*\b(?:includes?|including|lists?|listing|contains?|and|the)\s+",
    re.IGNORECASE | re.DOTALL,
)

# Reserve components that are not part of the roof assembly. An enclosure or
# equipment housing carries a roof but is not the dwelling's roof, so it is
# excluded from the roof factor while remaining in the full component list.
_NON_ROOF_STRUCTURES = ("trash", "enclosure", "carport", "shed", "mailbox", "kiosk", "gazebo")

ROOF_TERMS = ("roof", "shingle", "membrane", "built-up", "torch down", "tpo", "epdm")


def _clean_component_name(value: str) -> str:
    name = _NAME_LEAD.sub("", _text(value)).strip(" ,;")
    return " ".join(name.split())


def parse_reserve_components(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every reserve-study component whose useful life the study states.

    Returns one entry per component, deduplicated by name, with the years and the
    cost the study gives. A component the study lists without a life figure is not
    returned: an absent life is unknown, not zero.
    """
    found: dict[str, dict[str, Any]] = {}
    for record in records:
        haystack = " ".join([
            _text(record.get("normalized_fact")),
            _text(record.get("raw_source_text")),
        ])
        for match in _RESERVE_COMPONENT.finditer(haystack):
            name = _clean_component_name(match.group("name"))
            if not name or name.lower() in found:
                continue
            cost_text = match.group("cost")
            found[name.lower()] = {
                "name": name,
                "useful_life_years": int(match.group("life")),
                "remaining_years": int(match.group("remaining")),
                "replacement_cost": int(cost_text.replace(",", "")) if cost_text else None,
                "evidence_id": _text(record.get("evidence_id")) or None,
            }
    return sorted(found.values(), key=lambda item: item["remaining_years"])


def is_roof_component(name: str) -> bool:
    lowered = _text(name).lower()
    if any(term in lowered for term in _NON_ROOF_STRUCTURES):
        return False
    return any(term in lowered for term in ROOF_TERMS)


def summarize_remaining_life(components: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Weighted and shortest remaining life over a set of components.

    Both figures are reported because they answer different questions. The
    weighted average says how much life the assembly has left overall; the
    shortest says how soon the first part of it comes due. Two properties can
    share an average of thirteen years while one has a component due in three.
    """
    usable = [item for item in components if item.get("remaining_years") is not None]
    if not usable:
        return None

    weighted = [item for item in usable if item.get("replacement_cost")]
    total_cost = sum(int(item["replacement_cost"]) for item in weighted)
    if weighted and total_cost > 0:
        average = sum(
            int(item["remaining_years"]) * int(item["replacement_cost"]) for item in weighted
        ) / total_cost
        basis = "replacement_cost_share"
    else:
        # No cost figures: fall back to an unweighted mean and say so, rather than
        # implying a weighting that was not applied.
        average = sum(int(item["remaining_years"]) for item in usable) / len(usable)
        basis = "unweighted_mean"

    return {
        "weighted_average_years": round(average, 1),
        "shortest_component_years": min(int(item["remaining_years"]) for item in usable),
        "longest_component_years": max(int(item["remaining_years"]) for item in usable),
        "weighting": basis,
        "weighting_note": (
            "Replacement cost is used only as a proxy for relative scale. "
            "No dollar figure is reported as a buyer cost."
            if basis == "replacement_cost_share"
            else "The study states no cost for these components, so the mean is unweighted."
        ),
        "components_with_life": len(usable),
        "components_weighted": len(weighted),
        "partial": len(weighted) < len(usable),
        "components": [
            {key: value for key, value in item.items() if key != "evidence_id"}
            | {"evidence_id": item.get("evidence_id")}
            for item in usable
        ],
    }


def build_key_factors(
    evidence_records: list[dict[str, Any]],
    property_type: str,
) -> dict[str, Any]:
    """Continuous quantities the documents state, reported outside the two axes.

    Availability is uneven by design and is recorded rather than defaulted. A
    reserve study quantifies remaining life for an association's components, so
    these figures are normally present for an attached dwelling and absent for a
    detached one, whose inspection typically describes material and condition
    without a year figure. An absent factor is null, never zero.
    """
    components = parse_reserve_components(evidence_records)
    roof_components = [item for item in components if is_roof_component(item["name"])]

    roof = summarize_remaining_life(roof_components)
    if roof is not None:
        roof["source"] = "association_reserve_study"
        roof["basis"] = "Remaining useful life as stated by the reserve study."
    else:
        roof = {
            "weighted_average_years": None,
            "shortest_component_years": None,
            "source": None,
            "basis": (
                "No source states a remaining useful life for the roof. An inspection "
                "usually describes material and condition without a year figure."
            ),
            "components": [],
        }

    return {
        "roof_remaining_life": roof,
        "all_reserve_components": components,
        "availability_note": (
            "Remaining-life figures come from an association reserve study, so they are "
            "normally available for an attached dwelling and absent for a detached one. "
            "Compare this factor only within a cohort that shares an ownership form."
        ),
        "property_type_key": normalize_property_type(property_type),
    }


# --------------------------------------------------------------------------
# Condition metrics
#
# Counts of what the documents record. No count is weighted by cost or by how
# serious the reader might find it: that would be a repair estimate, which this
# project does not produce at any layer.
# --------------------------------------------------------------------------

# Points removed per occurrence, and the ceiling for that kind of deduction.
# Ceilings stop one heavily documented section from bottoming out the score:
# ten notes are worse than one, but not ten times worse, and without a cap the
# most thoroughly inspected property would rank last.
CONDITION_WEIGHTS: dict[str, dict[str, Any]] = {
    "significant_concern_findings": {"points": 25, "cap": 50, "label": "Findings the documents establish as significant concerns"},
    "notable_findings": {"points": 8, "cap": 24, "label": "Findings that matter but are not significant concerns"},
    "issue_records": {"points": 4, "cap": 20, "label": "Evidence records Layer 2 tones as an issue"},
    "attention_records": {"points": 2, "cap": 10, "label": "Evidence records Layer 2 tones as a note"},
    "safety_findings": {"points": 10, "cap": 20, "label": "Findings a source flagged as safety related"},
    "repair_recommended_records": {"points": 5, "cap": 15, "label": "Records where a source recommended repair"},
}

# --------------------------------------------------------------------------
# Disclosure metrics
#
# Missing information counts against a package. That is deliberate and is the
# point of this axis: a buyer reading two reports needs to know which one left
# more unanswered. Non-applicability is excluded upstream, so a property with
# no HOA is never penalised for having no HOA documents.
# --------------------------------------------------------------------------

DISCLOSURE_WEIGHTS: dict[str, dict[str, Any]] = {
    "open_questions": {"points": 8, "cap": 32, "label": "Matters the documents do not establish"},
    "unresolved_findings": {"points": 10, "cap": 30, "label": "Findings whose status is unresolved"},
    "source_differences": {"points": 6, "cap": 24, "label": "Subjects on which sources disagree"},
    "low_confidence_records": {"points": 5, "cap": 20, "label": "Records Layer 1 could not read cleanly"},
    "uncertain_records": {"points": 3, "cap": 12, "label": "Records where the source itself hedged"},
}

# A section carried only by seller answers is thinly documented however many
# answers there are, so the absence of any professional observation is scored
# once rather than per record.
NO_PROFESSIONAL_PENALTY = 20
NO_EVIDENCE_PENALTY = 40

# Professional records that all decline to examine the section leave it as
# undocumented as one with no professional record at all, so the deduction
# matches NO_PROFESSIONAL_PENALTY. Where some records do examine it, each stated
# limit is a gap in coverage and is scored per occurrence under a cap.
DOCUMENTED_ONLY_PENALTY = 20
LIMITATION_WEIGHT = {
    "points": 6,
    "cap": 18,
    "label": "Stated limits on what the inspection covered",
}

# Coverage bands. Counting stated limitations alone leaves silent gaps invisible:
# a section can omit five expected components and, so long as nobody wrote "not
# inspected", lose nothing. These bands deduct against the denominator instead, so
# what was never examined costs the same whether or not a report admits it.
#
# The floors are exclusive upper bounds on the covered ratio: a section covering
# nothing loses as much as one with no professional record at all, because the two
# leave a reader equally uninformed.
COVERAGE_BANDS: list[tuple[float, int, str]] = [
    (0.0001, 25, "None of the components a reader would expect were examined"),
    (0.5, 15, "Fewer than half the components a reader would expect were examined"),
    (0.8, 8, "Most but not all expected components were examined"),
]


def coverage_deduction(ratio: float | None) -> tuple[int, str]:
    """Points removed for expected components no professional record addressed."""
    if ratio is None:
        return 0, ""
    for ceiling, points, label in COVERAGE_BANDS:
        if ratio < ceiling:
            return points, label
    return 0, ""


def _capped(count: int, weight: dict[str, Any]) -> int:
    return min(count * int(weight["points"]), int(weight["cap"]))


def score_from_deductions(deductions: list[dict[str, Any]]) -> int:
    """A score is 100 less every deduction, floored at 0.

    Deductions are returned alongside the score so every lost point is
    attributable. An unexplained number would be impossible to argue with, and
    a buyer comparing two properties has to be able to see why they differ.
    """
    total = sum(int(item["points"]) for item in deductions)
    return max(0, 100 - total)


def build_condition_axis(counts: dict[str, int]) -> dict[str, Any]:
    """Condition score for one section, with its audit trail."""
    deductions: list[dict[str, Any]] = []
    for key, weight in CONDITION_WEIGHTS.items():
        count = int(counts.get(key, 0))
        if count <= 0:
            continue
        points = _capped(count, weight)
        deductions.append({
            "metric": key,
            "label": weight["label"],
            "count": count,
            "points": points,
            "capped": points < count * int(weight["points"]),
        })
    return {
        "score": score_from_deductions(deductions),
        "deductions": deductions,
        "counts": {key: int(counts.get(key, 0)) for key in CONDITION_WEIGHTS},
    }


def build_disclosure_axis(
    counts: dict[str, int],
    evidence_count: int,
    professional_count: int,
    limitation_count: int = 0,
    coverage_ratio: float | None = None,
    coverage_covered: int | None = None,
    coverage_expected: int | None = None,
) -> dict[str, Any]:
    """Disclosure score for one section, with its audit trail."""
    deductions: list[dict[str, Any]] = []

    coverage, coverage_label = examination_coverage(
        evidence_count, professional_count, limitation_count
    )

    if evidence_count == 0:
        deductions.append({
            "metric": "no_evidence",
            "label": "No evidence in the package for a section that applies",
            "count": 1,
            "points": NO_EVIDENCE_PENALTY,
            "capped": False,
        })
    elif professional_count == 0:
        deductions.append({
            "metric": "no_professional_observation",
            "label": "No inspector, specialist, or permit record; seller statements only",
            "count": 1,
            "points": NO_PROFESSIONAL_PENALTY,
            "capped": False,
        })
    elif coverage == DOCUMENTED_ONLY:
        # Professional records exist but every one states what was not covered.
        deductions.append({
            "metric": "documented_but_not_examined",
            "label": "Every professional record states what the inspection did not cover",
            "count": limitation_count,
            "points": DOCUMENTED_ONLY_PENALTY,
            "capped": False,
        })
    elif limitation_count > 0:
        points = _capped(limitation_count, LIMITATION_WEIGHT)
        deductions.append({
            "metric": "inspection_limitations",
            "label": LIMITATION_WEIGHT["label"],
            "count": limitation_count,
            "points": points,
            "capped": points < limitation_count * int(LIMITATION_WEIGHT["points"]),
        })

    # Expected components no professional record addressed. Deducted against the
    # denominator, so an omission costs the same whether or not a report admits it.
    coverage_points, coverage_reason = coverage_deduction(coverage_ratio)
    if coverage_points:
        missing = (
            int(coverage_expected) - int(coverage_covered)
            if coverage_expected is not None and coverage_covered is not None
            else 1
        )
        deductions.append({
            "metric": "expected_components_not_examined",
            "label": coverage_reason,
            "count": missing,
            "points": coverage_points,
            "capped": False,
        })

    for key, weight in DISCLOSURE_WEIGHTS.items():
        count = int(counts.get(key, 0))
        if count <= 0:
            continue
        points = _capped(count, weight)
        deductions.append({
            "metric": key,
            "label": weight["label"],
            "count": count,
            "points": points,
            "capped": points < count * int(weight["points"]),
        })

    return {
        "score": score_from_deductions(deductions),
        "examination": coverage,
        "examination_label": coverage_label,
        "deductions": deductions,
        "counts": {
            "evidence_records": evidence_count,
            "professional_records": professional_count,
            "inspection_limitation_records": limitation_count,
            **{key: int(counts.get(key, 0)) for key in DISCLOSURE_WEIGHTS},
        },
    }


# --------------------------------------------------------------------------
# Presentation bands
#
# Owned by the model so the renderer never derives a band itself. Bands are
# descriptive of the metric, not of the property: "thin" says the package is
# thin, not that the house is bad.
#
# The condition labels describe this axis' own deductions, not a verdict on the
# dwelling. An unscathed condition score means nothing was deducted here, which
# is not the same as a source confirming the section is sound: unresolved
# findings are deducted on the disclosure axis by design, so a section Layer 2
# calls unresolved can reach 100 with no adverse record and no clean bill of
# health either. Wording the top band as "nothing adverse recorded" made this
# axis assert an absence it never established -- the same error as reading a
# seller's "No" as a professional confirmation.
# --------------------------------------------------------------------------

CONDITION_BANDS = [
    (85, "clear", "No deductions on this axis"),
    (65, "minor", "Minor deductions"),
    (40, "notable", "Notable deductions"),
    (0, "significant", "Substantial deductions"),
]

DISCLOSURE_BANDS = [
    (85, "thorough", "Thoroughly documented"),
    (65, "adequate", "Adequately documented"),
    (40, "thin", "Thinly documented"),
    (0, "sparse", "Sparsely documented"),
]

# Condition band ceiling by Layer 2 status
#
# Layer 2 ranks `unresolved` above `notable` in severity: sources that conflict,
# or a finding awaiting confirmation, are more reason for a reader to look than a
# recorded-but-settled item. Those statuses route their deductions to the
# disclosure axis, which leaves the condition axis free to reach its top band on
# a section Layer 2 flagged. Capping the band -- never the score -- keeps the two
# axes unsynthesised while stopping the label from contradicting Layer 2.
#
# Only the band moves. The score stays exactly what the deductions produce, so
# the arithmetic remains auditable and reversible.
CONDITION_BAND_CEILING: dict[str, str] = {
    "unresolved": "minor",
    "significant_concern": "minor",
}

# A capped band says why, so the report never shows a demoted band without its
# reason. Keyed by Layer 2 status.
CONDITION_BAND_CAP_REASON: dict[str, str] = {
    "unresolved": (
        "Layer 2 records this section as unresolved. Its deductions fall on the "
        "disclosure axis, so this axis cannot report the section as undeducted."
    ),
    "significant_concern": (
        "Layer 2 records a significant concern in this section, so this axis "
        "does not report it as undeducted."
    ),
}


def band_for(score: int, bands: list[tuple[int, str, str]]) -> tuple[str, str]:
    for floor, slug, label in bands:
        if score >= floor:
            return slug, label
    return bands[-1][1], bands[-1][2]


def condition_band_for(
    score: int, layer2_status: str | None
) -> tuple[str, str, str | None]:
    """Band a condition score, capped by Layer 2's status for the section.

    Returns (slug, label, cap_reason). cap_reason is None when the score's own
    band already sits at or below the ceiling, so a demotion is always
    accompanied by its explanation and never inferred by the renderer.
    """
    slug, label = band_for(score, CONDITION_BANDS)
    ceiling = CONDITION_BAND_CEILING.get(_text(layer2_status))
    if ceiling is None:
        return slug, label, None

    order = [entry[1] for entry in CONDITION_BANDS]
    if order.index(slug) >= order.index(ceiling):
        return slug, label, None

    capped_label = next(
        entry[2] for entry in CONDITION_BANDS if entry[1] == ceiling
    )
    return ceiling, capped_label, CONDITION_BAND_CAP_REASON.get(_text(layer2_status))
