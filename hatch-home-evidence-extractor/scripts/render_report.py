#!/usr/bin/env python3
"""Render property_evidence_report.html from property_evidence.json."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from html import escape
from pathlib import Path
from typing import Any

CATEGORY_LABELS = {
    "property_identity": "Property Identity",
    "structure": "Structure",
    "foundation": "Foundation",
    "roof_attic": "Roof / Attic",
    "exterior": "Exterior",
    "site": "Site",
    "grading_drainage": "Grading / Drainage",
    "water_moisture": "Water / Moisture",
    "plumbing": "Plumbing",
    "sewer_septic": "Sewer / Septic",
    "electrical": "Electrical",
    "hvac": "HVAC",
    "water_heater": "Water Heater",
    "windows_doors": "Windows / Doors",
    "interior": "Interior",
    "appliances": "Appliances",
    "fireplace_chimney": "Fireplace / Chimney",
    "pool_spa": "Pool / Spa",
    "wdo_pest": "WDO / Pest",
    "environmental": "Environmental",
    "lead": "Lead",
    "asbestos": "Asbestos",
    "mold": "Mold",
    "natural_hazards": "Natural Hazards",
    "seismic": "Seismic",
    "fire_wildfire": "Fire / Wildfire",
    "solar": "Solar",
    "utilities": "Utilities",
    "permits_renovations": "Permits / Renovations",
    "code_violations": "Code Violations",
    "safety_compliance": "Safety / Compliance",
    "accessory_structures": "Accessory Structures",
    "adu": "ADU",
    "boundaries_encroachments": "Boundaries / Encroachments",
    "easements": "Easements",
    "title": "Title",
    "liens_encumbrances": "Liens / Encumbrances",
    "taxes_assessments": "Taxes / Assessments",
    "hoa": "HOA",
    "insurance": "Insurance",
    "occupancy_tenancy": "Occupancy / Tenancy",
    "legal_disputes": "Legal Disputes",
    "neighborhood_nuisances": "Neighborhood / Nuisances",
    "mls_property_marketing": "MLS / Property Marketing",
    "other": "Other",
}

DOCUMENT_GROUPS: list[tuple[str, str, set[str]]] = [
    (
        "disclosure_forms",
        "Disclosure Forms",
        {
            "spq",
            "tds",
            "avid",
            "seller_disclosure",
            "agent_visual_inspection",
            "transfer_disclosure_statement",
            "seller_property_questionnaire",
        },
    ),
    (
        "inspection_reports",
        "Inspection Reports",
        {
            "home_inspection",
            "pest_wdo",
            "roof_inspection",
            "sewer_inspection",
            "chimney_inspection",
            "pool_spa_inspection",
            "specialist_inspection",
        },
    ),
    (
        "repair_work_authorizations",
        "Repair / Work Authorizations",
        {
            "wdo_repair_authorization",
            "repair_authorization",
            "repair_invoice",
            "repair_bid",
            "contractor_estimate",
            "work_authorization",
            "clearance",
            "warranty",
        },
    ),
    (
        "hoa_documents",
        "HOA Documents",
        {
            "hoa",
            "hoa_disclosure",
            "hoa_docs",
            "ccrs",
            "budget",
            "reserve_study",
            "meeting_minutes",
            "master_insurance",
        },
    ),
    (
        "solar_energy_documents",
        "Solar / Energy Documents",
        {
            "solar",
            "solar_agreement",
            "solar_advisory",
            "energy_report",
        },
    ),
    (
        "title_public_records",
        "Title / Public Records",
        {
            "preliminary_title",
            "title",
            "property_detail",
            "public_record",
            "county_record",
            "tax_record",
        },
    ),
    (
        "hazard_statutory_advisories",
        "NHD / Hazard / Statutory Advisories",
        {
            "nhd",
            "natural_hazard_disclosure",
            "local_state_advisory",
            "environmental",
            "lead_disclosure",
            "earthquake_disclosure",
            "wildfire_advisory",
        },
    ),
    (
        "permit_government_records",
        "Permit / Government Records",
        {
            "permit",
            "building_permit",
            "municipal_record",
            "government_record",
        },
    ),
    (
        "insurance_documents",
        "Insurance Documents",
        {
            "insurance",
            "homeowners_insurance",
            "claims_history",
        },
    ),
    (
        "mls_listing_materials",
        "MLS / Listing Materials",
        {
            "mls",
            "listing",
            "marketing",
        },
    ),
    (
        "transaction_forms",
        "Transaction Forms",
        {
            "transaction_document",
            "purchase_contract",
            "buyer_advisory",
            "tax_document",
            "firpta",
            "cover_sheet",
        },
    ),
    (
        "other_unclear_documents",
        "Other / Unclear Documents",
        {
            "other",
            "unclear",
        },
    ),
]

DOCUMENT_GROUP_ORDER = [key for key, _, _ in DOCUMENT_GROUPS]
DOCUMENT_GROUP_LABELS = {key: label for key, label, _ in DOCUMENT_GROUPS}
DOCUMENT_TYPE_TO_GROUP = {
    doc_type: key
    for key, _, doc_types in DOCUMENT_GROUPS
    for doc_type in doc_types
}
DEFAULT_DOCUMENT_GROUP = "other_unclear_documents"


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def humanize(value: Any) -> str:
    return str(value).replace("_", " ").strip().title()


def normalize_key(value: Any) -> str:
    return str(value or "").strip().lower().replace("-", "_").replace(" ", "_")


def document_group_for_type(document_type: Any) -> str:
    doc_type = normalize_key(document_type)
    return DOCUMENT_TYPE_TO_GROUP.get(doc_type, DEFAULT_DOCUMENT_GROUP)


def document_group_for_doc(doc: dict[str, Any] | None) -> str:
    if not isinstance(doc, dict):
        return DEFAULT_DOCUMENT_GROUP

    group_key = document_group_for_type(doc.get("document_type"))
    if group_key != DEFAULT_DOCUMENT_GROUP:
        return group_key

    # Use conservative file/title hints only when document_type is not informative.
    haystack = normalize_key(" ".join(text(doc.get(key)) for key in ["file_name", "title"]))
    hint_groups = [
        ("hoa_documents", ["hoa", "ccr", "reserve_study", "meeting_minutes"]),
        ("solar_energy_documents", ["solar", "nem", "goodleap", "photovoltaic"]),
        ("title_public_records", ["prelim", "title", "escrow", "deed", "vesting"]),
        ("hazard_statutory_advisories", ["nhd", "hazard", "earthquake", "wildfire", "lead", "environmental"]),
        ("permit_government_records", ["permit", "building_safety", "city_of"]),
        ("insurance_documents", ["insurance", "claim"]),
        ("mls_listing_materials", ["mls", "listing"]),
        ("inspection_reports", ["inspection", "wdo", "pest"]),
        ("repair_work_authorizations", ["repair", "work_authorization", "clearance"]),
        ("transaction_forms", ["firpta", "buyer", "advisory", "cover", "transaction"]),
    ]
    for candidate, hints in hint_groups:
        if any(hint in haystack for hint in hints):
            return candidate
    return group_key


def document_group_label(group_key: str) -> str:
    return DOCUMENT_GROUP_LABELS.get(group_key, humanize(group_key))


def ordered_group_keys(keys: set[str]) -> list[str]:
    ordered = [key for key in DOCUMENT_GROUP_ORDER if key in keys]
    ordered.extend(sorted(keys - set(ordered)))
    return ordered


def text(value: Any) -> str:
    if value is None or value == "none":
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float)):
        return f"{value:g}"
    if isinstance(value, list):
        parts = [text(item) for item in value]
        return "; ".join(part for part in parts if part)
    if isinstance(value, dict):
        if "value" in value and set(value).issubset({"value", "sources", "notes"}):
            rendered = text(value.get("value"))
            note = text(value.get("notes"))
            if rendered and note:
                return f"{rendered} ({note})"
            return rendered or note
        pairs = []
        for key, child in value.items():
            if key in {"sources", "related_evidence_ids", "related_amount_ids"}:
                continue
            rendered = text(child)
            if rendered:
                pairs.append(f"{humanize(key)}: {rendered}")
        return "; ".join(pairs)
    return str(value)


def esc(value: Any) -> str:
    return escape(text(value))


def money(amount: Any, currency: str = "USD") -> str:
    if amount == "none" or amount is None:
        return ""
    if isinstance(amount, str):
        return escape(amount)
    try:
        rendered = f"{float(amount):,.2f}".rstrip("0").rstrip(".")
    except Exception:
        rendered = str(amount)
    if currency == "USD":
        return f"${escape(rendered)}"
    return f"{escape(str(currency))} {escape(rendered)}"


def source_label(source: dict[str, Any]) -> str:
    doc = source.get("document_id", "")
    page = source.get("page", "")
    if page and page != "none":
        return f"{doc} p. {page}"
    return str(doc)


def render_sources(sources: list[dict[str, Any]]) -> str:
    chips = []
    for source in sources or []:
        if not isinstance(source, dict):
            continue
        label = source_label(source)
        file_name = source.get("file_name", "")
        title = f' title="{escape(str(file_name))}"' if file_name else ""
        chips.append(f"<span class=\"source\"{title}>{escape(label)}</span>")
    return " ".join(chips)


def chip(label: str, value: Any = None) -> str:
    rendered = text(value if value is not None else label)
    if not rendered:
        return ""
    if value is None:
        return f"<span>{escape(rendered)}</span>"
    return f"<span><b>{escape(label)}:</b> {escape(rendered)}</span>"


def section(title: str, body: str, section_id: str = "") -> str:
    if not body.strip():
        return ""
    id_attr = f' id="{escape(section_id)}"' if section_id else ""
    return f"<section{id_attr}><h2>{escape(title)}</h2>{body}</section>"


def render_toc(sections: list[tuple[str, str, str]]) -> str:
    links = "".join(
        f"<a href=\"#{escape(section_id)}\">{escape(label)}</a>"
        for section_id, label, _ in sections
    )
    return (
        "<nav class=\"toc\" aria-label=\"Report sections\">"
        "<div class=\"toc-title\">Sections</div>"
        f"{links}"
        "</nav>"
    )


def overview_card(prop: dict[str, Any], key: str, label: str) -> str:
    value = text(prop.get(key))
    if not value:
        return ""
    return f"<dl class=\"overview-card\"><dt>{escape(label)}</dt><dd>{escape(value)}</dd></dl>"


def render_property(prop: dict[str, Any]) -> str:
    rows = [
        [("address", "Address"), ("year_built", "Year Built"), ("property_type", "Type")],
        [("living_area", "Living Area"), ("lot_size", "Lot Size")],
        [("bedrooms", "Beds"), ("bathrooms", "Baths"), ("stories", "Stories")],
        [("apn", "APN"), ("garage", "Garage"), ("hoa_status", "HOA"), ("title_vesting", "Title Vesting"), ("zoning", "Zoning")],
    ]
    rendered_rows = []
    for index, row in enumerate(rows, start=1):
        cards = [overview_card(prop, key, label) for key, label in row]
        cards = [card for card in cards if card]
        if cards:
            rendered_rows.append(
                f"<div class=\"overview-row overview-row-{index}\">{''.join(cards)}</div>"
            )
    return "<div class=\"overview\">" + "".join(rendered_rows) + "</div>" if rendered_rows else "<p>No property overview fields were established.</p>"


def render_document_table(documents: list[dict[str, Any]]) -> str:
    rows = []
    for doc in documents:
        rows.append(
            "<tr>"
            f"<td>{esc(doc.get('document_id'))}</td>"
            f"<td>{esc(doc.get('file_name'))}</td>"
            f"<td>{esc(doc.get('document_type'))}</td>"
            f"<td>{esc(doc.get('document_date') or doc.get('inspection_date') or doc.get('signature_date'))}</td>"
            f"<td>{esc(doc.get('page_count'))}</td>"
            f"<td>{esc(doc.get('property_specificity'))}</td>"
            f"<td>{'Yes' if doc.get('ocr_required') else 'No'}</td>"
            f"<td>{esc(doc.get('document_quality'))} / {esc(doc.get('completeness'))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>ID</th><th>File</th><th>Type</th><th>Date</th>"
        "<th>Pages</th><th>Specificity</th><th>OCR</th><th>Quality</th></tr></thead>"
        f"<tbody>{''.join(rows)}</tbody></table>"
    )


def render_documents(documents: list[dict[str, Any]]) -> str:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for doc in documents:
        grouped[document_group_for_doc(doc)].append(doc)

    blocks = []
    for group_key in ordered_group_keys(set(grouped)):
        docs = grouped[group_key]
        blocks.append(
            "<div class=\"doc-group\">"
            f"<h3 class=\"doc-group-heading\">{escape(document_group_label(group_key))}"
            f" <span>{len(docs)} docs</span></h3>"
            f"{render_document_table(docs)}"
            "</div>"
        )
    return "".join(blocks)


def group_documents(documents: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for doc in documents:
        grouped[document_group_for_doc(doc)].append(doc)
    return grouped


def render_classifications(items: list[dict[str, Any]]) -> str:
    labels = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        scheme = text(item.get("scheme"))
        value = text(item.get("value"))
        if scheme and value:
            labels.append(f"{humanize(scheme)}: {value}")
        elif value:
            labels.append(value)
    return "; ".join(labels)


def evidence_card(record: dict[str, Any]) -> str:
    meta = [
        chip("Subject", f"{record.get('category')}/{record.get('subcategory')}"),
        chip("Type", record.get("statement_type")),
        chip("Response", record.get("claim_response")),
        chip("Certainty", record.get("claim_certainty")),
        chip("Item", record.get("item_number")),
        chip("Inspection", record.get("inspection_status")),
        chip("Confidence", record.get("extraction_confidence")),
    ]
    meta.extend([chip("Location", record.get("location")), chip("Component", record.get("component"))])
    class_text = render_classifications(record.get("source_classifications", []))
    if class_text:
        meta.append(chip("Source Class", class_text))

    permit_bits = []
    for key, label in [
        ("permit_number", "Permit"),
        ("permit_status", "Permit Status"),
        ("permit_scope", "Permit Scope"),
        ("permit_final_date", "Permit Final"),
    ]:
        rendered = text(record.get(key))
        if rendered:
            permit_bits.append(f"<b>{escape(label)}:</b> {escape(rendered)}")

    value_bits = []
    value = text(record.get("value"))
    amount = money(record.get("amount"), record.get("currency", "USD"))
    recommendation = text(record.get("recommendation"))
    related_topics = text(record.get("related_topics"))
    notes = text(record.get("notes"))
    if value:
        value_bits.append(f"<b>Value:</b> {escape(value)}")
    if amount:
        value_bits.append(f"<b>Amount:</b> {amount}")
    if recommendation:
        value_bits.append(f"<b>Recommendation:</b> {escape(recommendation)}")
    if record.get("specialist_recommended") is True:
        value_bits.append("<b>Specialist:</b> Recommended")
    if record.get("further_inspection_recommended") is True:
        value_bits.append("<b>Further inspection:</b> Recommended")
    value_bits.extend(permit_bits)
    if related_topics:
        value_bits.append(f"<b>Related:</b> {escape(related_topics)}")

    value_html = "<p>" + " | ".join(value_bits) + "</p>" if value_bits else ""
    notes_html = f'<p class="notes">{escape(notes)}</p>' if notes else ""
    return (
        "<article class=\"evidence-card\">"
        f"<div class=\"record-id\">{esc(record.get('evidence_id'))}</div>"
        f"<h3>{esc(record.get('normalized_fact'))}</h3>"
        f"<div class=\"meta\">{''.join(item for item in meta if item)}</div>"
        f"<p class=\"raw\">{esc(record.get('raw_source_text'))}</p>"
        f"{value_html}"
        f"{notes_html}"
        f"<div class=\"sources\">{render_sources(record.get('sources', []))}</div>"
        "</article>"
    )


def render_grouped(
    records: list[dict[str, Any]],
    allowed_categories: set[str] | None = None,
    heading_tag: str = "h3",
) -> str:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        category = record.get("category", "other")
        if allowed_categories is not None and category not in allowed_categories:
            continue
        grouped[category].append(record)

    blocks = []
    seen: set[str] = set()
    for category in CATEGORY_LABELS:
        items = grouped.get(category, [])
        if items:
            cards = "".join(evidence_card(item) for item in items)
            blocks.append(
                f"<{heading_tag} class=\"group-heading\">{escape(CATEGORY_LABELS.get(category, category))}</{heading_tag}>"
                f"<div class=\"grid\">{cards}</div>"
            )
            seen.add(category)
    for category in sorted(set(grouped) - seen):
        items = grouped.get(category, [])
        cards = "".join(evidence_card(item) for item in items)
        blocks.append(
            f"<{heading_tag} class=\"group-heading\">{escape(humanize(category))}</{heading_tag}>"
            f"<div class=\"grid\">{cards}</div>"
        )
    return "".join(blocks)


def document_groups_for_sources(
    sources: list[dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    groups = []
    for source in sources or []:
        if not isinstance(source, dict):
            continue
        doc = documents_by_id.get(str(source.get("document_id", "")))
        group_key = document_group_for_doc(doc)
        if group_key not in groups:
            groups.append(group_key)
    return groups or [DEFAULT_DOCUMENT_GROUP]


def render_evidence_by_document_group(
    records: list[dict[str, Any]],
    documents: list[dict[str, Any]],
) -> str:
    documents_by_id = {str(doc.get("document_id")): doc for doc in documents}
    records_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_group: dict[str, set[str]] = defaultdict(set)

    for record in records:
        record_id = str(record.get("evidence_id", id(record)))
        for group_key in document_groups_for_sources(record.get("sources", []), documents_by_id):
            if record_id in seen_by_group[group_key]:
                continue
            records_by_group[group_key].append(record)
            seen_by_group[group_key].add(record_id)

    blocks = []
    for group_key in ordered_group_keys(set(records_by_group)):
        items = records_by_group[group_key]
        blocks.append(
            "<div class=\"document-evidence-group\">"
            f"<h3 class=\"doc-group-heading\">{escape(document_group_label(group_key))}"
            f" <span>{len(items)} records</span></h3>"
            f"{render_grouped(items, heading_tag='h4')}"
            "</div>"
        )
    return "".join(blocks)


def group_evidence_records(
    records: list[dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    records_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_group: dict[str, set[str]] = defaultdict(set)

    for record in records:
        record_id = str(record.get("evidence_id", id(record)))
        for group_key in document_groups_for_sources(record.get("sources", []), documents_by_id):
            if record_id in seen_by_group[group_key]:
                continue
            records_by_group[group_key].append(record)
            seen_by_group[group_key].add(record_id)
    return records_by_group


def group_items_by_sources(
    items: list[dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
    id_key: str,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_group: dict[str, set[str]] = defaultdict(set)
    for item in items or []:
        item_id = str(item.get(id_key, id(item)))
        if not item.get("sources"):
            continue
        for group_key in document_groups_for_sources(item.get("sources", []), documents_by_id):
            if item_id in seen_by_group[group_key]:
                continue
            grouped[group_key].append(item)
            seen_by_group[group_key].add(item_id)
    return grouped


def groups_for_evidence_ids(
    evidence_ids: list[Any],
    evidence_by_id: dict[str, dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    groups = []
    for evidence_id in evidence_ids or []:
        record = evidence_by_id.get(str(evidence_id))
        if not record:
            continue
        for group_key in document_groups_for_sources(record.get("sources", []), documents_by_id):
            if group_key not in groups:
                groups.append(group_key)
    return groups


def group_items_by_evidence_ids(
    items: list[dict[str, Any]],
    evidence_by_id: dict[str, dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
    id_key: str,
    evidence_keys: list[str],
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_group: dict[str, set[str]] = defaultdict(set)
    for item in items or []:
        item_id = str(item.get(id_key, id(item)))
        group_keys: list[str] = []
        for evidence_key in evidence_keys:
            value = item.get(evidence_key, [])
            if not isinstance(value, list):
                value = [value]
            for group_key in groups_for_evidence_ids(value, evidence_by_id, documents_by_id):
                if group_key not in group_keys:
                    group_keys.append(group_key)
        for group_key in group_keys or [DEFAULT_DOCUMENT_GROUP]:
            if item_id in seen_by_group[group_key]:
                continue
            grouped[group_key].append(item)
            seen_by_group[group_key].add(item_id)
    return grouped


def group_missing_information(
    items: list[dict[str, Any]],
    evidence_by_id: dict[str, dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_by_group: dict[str, set[str]] = defaultdict(set)
    for item in items or []:
        item_id = str(item.get("missing_id", id(item)))
        group_keys = []
        for ref in item.get("referenced_by", []) or []:
            ref_id = str(ref)
            doc = documents_by_id.get(ref_id)
            if doc:
                group_key = document_group_for_doc(doc)
                if group_key not in group_keys:
                    group_keys.append(group_key)
                continue
            for group_key in groups_for_evidence_ids([ref_id], evidence_by_id, documents_by_id):
                if group_key not in group_keys:
                    group_keys.append(group_key)
        for group_key in group_keys or [DEFAULT_DOCUMENT_GROUP]:
            if item_id in seen_by_group[group_key]:
                continue
            grouped[group_key].append(item)
            seen_by_group[group_key].add(item_id)
    return grouped


def render_document_category_section(
    group_key: str,
    documents: list[dict[str, Any]],
    records: list[dict[str, Any]],
    related: dict[str, list[dict[str, Any]]],
) -> str:
    blocks = []
    if documents:
        blocks.append(subsection("Documents", render_document_table(documents)))
    else:
        blocks.append('<p class="empty">No source documents assigned to this category.</p>')

    if records:
        blocks.append(subsection("Extracted Evidence", render_grouped(records, heading_tag="h4")))
    else:
        blocks.append('<p class="empty">No extracted evidence records assigned to this category.</p>')

    blocks.extend(
        [
            subsection("Repair Events", render_repairs(related.get("repair_events", []))),
            subsection("Explicit Financial Amounts", render_amounts(related.get("quoted_amounts", []))),
            subsection("System Components", render_components(related.get("system_components", []))),
            subsection("Evidence Relationships", render_relationships(related.get("evidence_relationships", []))),
            subsection("Source Differences", render_differences(related.get("source_differences", []))),
            subsection("Missing Information", render_missing(related.get("missing_information", []))),
        ]
    )

    return section(document_group_label(group_key), "".join(blocks), group_key)


def render_document_category_sections(data: dict[str, Any]) -> list[tuple[str, str, str]]:
    documents = data.get("documents", [])
    records = data.get("evidence_records", [])
    documents_by_id = {str(doc.get("document_id")): doc for doc in documents}
    evidence_by_id = {str(record.get("evidence_id")): record for record in records}

    docs_by_group = group_documents(documents)
    records_by_group = group_evidence_records(records, documents_by_id)
    amounts_by_group = group_items_by_sources(data.get("quoted_amounts", []), documents_by_id, "amount_id")

    repairs_by_group = group_items_by_sources(data.get("repair_events", []), documents_by_id, "repair_id")
    repairs_by_evidence_group = group_items_by_evidence_ids(
        data.get("repair_events", []),
        evidence_by_id,
        documents_by_id,
        "repair_id",
        ["related_evidence_ids"],
    )
    for group_key, items in repairs_by_evidence_group.items():
        known = {str(item.get("repair_id", id(item))) for item in repairs_by_group[group_key]}
        repairs_by_group[group_key].extend(item for item in items if str(item.get("repair_id", id(item))) not in known)

    components_by_group = group_items_by_sources(data.get("system_components", []), documents_by_id, "component_id")
    components_by_evidence_group = group_items_by_evidence_ids(
        data.get("system_components", []),
        evidence_by_id,
        documents_by_id,
        "component_id",
        ["related_evidence_ids"],
    )
    for group_key, items in components_by_evidence_group.items():
        known = {str(item.get("component_id", id(item))) for item in components_by_group[group_key]}
        components_by_group[group_key].extend(item for item in items if str(item.get("component_id", id(item))) not in known)

    relationships_by_group = group_items_by_evidence_ids(
        data.get("evidence_relationships", []),
        evidence_by_id,
        documents_by_id,
        "relationship_id",
        ["from_evidence_id", "to_evidence_id"],
    )
    differences_by_group = group_items_by_evidence_ids(
        data.get("source_differences", []),
        evidence_by_id,
        documents_by_id,
        "difference_id",
        ["evidence_ids"],
    )
    missing_by_group = group_missing_information(data.get("missing_information", []), evidence_by_id, documents_by_id)

    sections: list[tuple[str, str, str]] = []
    for group_key in DOCUMENT_GROUP_ORDER:
        related = {
            "repair_events": repairs_by_group.get(group_key, []),
            "quoted_amounts": amounts_by_group.get(group_key, []),
            "system_components": components_by_group.get(group_key, []),
            "evidence_relationships": relationships_by_group.get(group_key, []),
            "source_differences": differences_by_group.get(group_key, []),
            "missing_information": missing_by_group.get(group_key, []),
        }
        section_html = render_document_category_section(
            group_key,
            docs_by_group.get(group_key, []),
            records_by_group.get(group_key, []),
            related,
        )
        if section_html:
            sections.append((group_key, document_group_label(group_key), section_html))
    return sections


def subsection(title: str, body: str) -> str:
    if not body.strip():
        return ""
    return f"<div class=\"subsection\"><h3>{escape(title)}</h3>{body}</div>"


def render_structured_indexes(data: dict[str, Any]) -> str:
    return "".join(
        [
            subsection("Evidence Relationships", render_relationships(data.get("evidence_relationships", []))),
            subsection("Repair Events", render_repairs(data.get("repair_events", []))),
            subsection("Explicit Financial Amounts", render_amounts(data.get("quoted_amounts", []))),
            subsection("System Components", render_components(data.get("system_components", []))),
            subsection("Source Differences", render_differences(data.get("source_differences", []))),
            subsection("Missing Information", render_missing(data.get("missing_information", []))),
        ]
    )


def render_amounts(amounts: list[dict[str, Any]]) -> str:
    rows = []
    for item in amounts:
        parent = text(item.get("parent_amount_id"))
        scope = text(item.get("scope_relationship"))
        included = "Yes" if item.get("included_in_parent") is True else "No"
        rows.append(
            "<tr>"
            f"<td>{esc(item.get('amount_id'))}</td>"
            f"<td>{esc(item.get('category'))}</td>"
            f"<td>{esc(item.get('description'))}</td>"
            f"<td>{money(item.get('amount'), item.get('currency', 'USD'))}</td>"
            f"<td>{esc(item.get('financial_status'))}</td>"
            f"<td>{escape(scope)}{f' of {escape(parent)}' if parent else ''}{' (included)' if item.get('included_in_parent') else ''}</td>"
            f"<td>{render_sources(item.get('sources', []))}</td>"
            f"<td>{esc(item.get('notes'))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>ID</th><th>Category</th><th>Description</th><th>Amount</th>"
        "<th>Status</th><th>Scope</th><th>Source</th><th>Notes</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_relationships(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        rows.append(
            "<tr>"
            f"<td>{esc(item.get('relationship_id'))}</td>"
            f"<td>{esc(item.get('relationship_type'))}</td>"
            f"<td>{esc(item.get('from_evidence_id'))} -> {esc(item.get('to_evidence_id'))}</td>"
            f"<td>{esc(item.get('relationship_basis'))}</td>"
            f"<td>{esc(item.get('notes'))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return "<table><thead><tr><th>ID</th><th>Type</th><th>Evidence</th><th>Basis</th><th>Notes</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def render_repairs(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        costs = []
        for key, label in [("quoted_cost", "Quoted"), ("contracted_cost", "Contracted"), ("paid_cost", "Paid")]:
            rendered = money(item.get(key)) or text(item.get(key))
            if rendered:
                costs.append(f"{label}: {rendered}")
        detail = [
            text(item.get("location")),
            text(item.get("component")),
            text(item.get("contractor")),
            text(item.get("permit_status")),
            text(item.get("warranty")),
        ]
        rows.append(
            "<tr>"
            f"<td>{esc(item.get('repair_id'))}</td>"
            f"<td>{esc(item.get('description'))}</td>"
            f"<td>{esc(item.get('completion_status'))}</td>"
            f"<td>{esc(item.get('event_date'))}</td>"
            f"<td>{escape('; '.join(x for x in detail if x))}</td>"
            f"<td>{escape('; '.join(costs))}</td>"
            f"<td>{escape(', '.join(str(x) for x in item.get('related_evidence_ids', [])))}</td>"
            f"<td>{render_sources(item.get('sources', []))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>ID</th><th>Description</th><th>Status</th><th>Date</th>"
        "<th>Details</th><th>Costs</th><th>Evidence</th><th>Source</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_differences(diffs: list[dict[str, Any]]) -> str:
    rows = []
    for diff in diffs:
        basis = []
        for key in ["temporal_context", "difference_basis"]:
            rendered = text(diff.get(key))
            if rendered:
                basis.append(f"{humanize(key)}: {rendered}")
        rows.append(
            "<tr>"
            f"<td>{esc(diff.get('difference_id'))}</td>"
            f"<td>{esc(diff.get('topic'))}</td>"
            f"<td>{esc(diff.get('difference_type'))}</td>"
            f"<td>{esc(diff.get('summary'))}</td>"
            f"<td>{escape('; '.join(basis))}</td>"
            f"<td>{escape(', '.join(str(x) for x in diff.get('evidence_ids', [])))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return "<table><thead><tr><th>ID</th><th>Topic</th><th>Type</th><th>Summary</th><th>Basis</th><th>Evidence</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"


def render_missing(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        rows.append(
            "<tr>"
            f"<td>{esc(item.get('missing_id'))}</td>"
            f"<td>{esc(item.get('category'))}</td>"
            f"<td>{esc(item.get('missing_type'))}</td>"
            f"<td>{esc(item.get('description'))}</td>"
            f"<td>{esc(item.get('expectation_basis'))}</td>"
            f"<td>{escape(', '.join(str(x) for x in item.get('referenced_by', [])))}</td>"
            f"<td>{esc(item.get('notes'))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>ID</th><th>Category</th><th>Type</th><th>Description</th>"
        "<th>Expectation Basis</th><th>Referenced By</th><th>Notes</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def summary_item_rows(items: list[dict[str, Any]], group: str) -> list[str]:
    rows = []
    for item in items or []:
        rows.append(
            "<tr>"
            f"<td>{escape(group)}</td>"
            f"<td>{esc(item.get('description'))}</td>"
            f"<td>{esc(item.get('value'))}</td>"
            f"<td>{escape(', '.join(str(x) for x in item.get('related_evidence_ids', [])))}</td>"
            f"<td>{render_sources(item.get('sources', []))}</td>"
            f"<td>{esc(item.get('notes'))}</td>"
            "</tr>"
        )
    return rows


def render_hoa(hoa: dict[str, Any]) -> str:
    if not isinstance(hoa, dict):
        return ""

    overview_items = [
        ("Applicable", hoa.get("applicable")),
        ("HOA Name", hoa.get("hoa_name")),
        ("Management", hoa.get("management_company")),
        ("Dues", f"{money(hoa.get('dues', {}).get('amount'))} {text(hoa.get('dues', {}).get('frequency'))}".strip()),
        ("Reserve Study", text(hoa.get("reserve_study"))),
        ("Master Insurance", text(hoa.get("master_insurance"))),
    ]
    overview = []
    for label, value in overview_items:
        rendered = text(value)
        if rendered:
            overview.append(f"<div><dt>{escape(label)}</dt><dd>{escape(rendered)}</dd></div>")

    rows: list[str] = []
    for key in [
        "special_assessments",
        "pending_assessments",
        "budget_records",
        "litigation",
        "meeting_minutes",
        "capital_projects",
        "maintenance_responsibilities",
    ]:
        rows.extend(summary_item_rows(hoa.get(key, []), humanize(key)))

    restrictions = hoa.get("restrictions", {})
    if isinstance(restrictions, dict):
        for key in ["rental", "pet", "parking", "architectural", "other"]:
            rows.extend(summary_item_rows(restrictions.get(key, []), f"{humanize(key)} Restriction"))

    sources = render_sources(hoa.get("sources", []))
    if not overview and not rows and not sources:
        return ""
    table = ""
    if rows:
        table = (
            "<table><thead><tr><th>Group</th><th>Description</th><th>Value</th><th>Evidence</th>"
            "<th>Source</th><th>Notes</th></tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table>"
        )
    source_html = f"<div class=\"sources\">{sources}</div>" if sources else ""
    overview_html = "<dl class=\"overview\">" + "".join(overview) + "</dl>" if overview else ""
    return overview_html + table + source_html


def render_components(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        details = []
        for key in ["manufacturer", "model", "serial_number", "fuel_type", "age", "installation_date"]:
            rendered = text(item.get(key))
            if rendered:
                details.append(f"{humanize(key)}: {rendered}")
        rows.append(
            "<tr>"
            f"<td>{esc(item.get('component_id'))}</td>"
            f"<td>{esc(item.get('category'))}</td>"
            f"<td>{esc(item.get('component'))}</td>"
            f"<td>{esc(item.get('location'))}</td>"
            f"<td>{escape('; '.join(details))}</td>"
            f"<td>{escape(', '.join(str(x) for x in item.get('related_evidence_ids', [])))}</td>"
            f"<td>{render_sources(item.get('sources', []))}</td>"
            "</tr>"
        )
    if not rows:
        return ""
    return (
        "<table><thead><tr><th>ID</th><th>Category</th><th>Component</th><th>Location</th>"
        "<th>Details</th><th>Evidence</th><th>Source</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_html(data: dict[str, Any]) -> str:
    records = data.get("evidence_records", [])
    documents = data.get("documents", [])

    metadata = data.get("extraction_metadata", {})

    rendered_sections = [
        (
            "property-overview",
            "Property Metadata",
            section("Property Metadata", render_property(data.get("property", {})), "property-overview"),
        ),
        (
            "documents-reviewed",
            "Documents Reviewed",
            section("Documents Reviewed", render_documents(documents), "documents-reviewed"),
        ),
        *render_document_category_sections(data),
    ]
    body = "".join(section_html for _, _, section_html in rendered_sections)
    toc = render_toc(rendered_sections)

    generated = esc(metadata.get("generated_at"))
    stats = (
        f"{len(data.get('documents', []))} documents | "
        f"{len(records)} evidence records | "
        f"{len(data.get('quoted_amounts', []))} amounts | "
        f"{len(data.get('repair_events', []))} repair events"
    )
    title = text(data.get("property", {}).get("address")) or "Disclosure Evidence Report"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} - Disclosure Evidence Report</title>
<style>
:root {{
  color-scheme: light;
  --bg: #f7f7f4;
  --ink: #1e2428;
  --muted: #657178;
  --line: #d9ddd7;
  --panel: #ffffff;
  --accent: #245b54;
  --accent-soft: #e4efec;
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background: var(--bg);
  color: var(--ink);
  line-height: 1.45;
}}
header {{
  padding: 32px max(24px, calc((100vw - 1160px) / 2)) 18px;
  border-bottom: 1px solid var(--line);
  background: var(--panel);
}}
h1 {{ margin: 0 0 8px; font-size: clamp(28px, 4vw, 44px); letter-spacing: 0; }}
.subtitle {{ margin: 0; color: var(--muted); }}
main.report-shell {{
  max-width: 1360px;
  margin: 0 auto;
  padding: 24px;
  display: grid;
  grid-template-columns: 230px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}}
.report-content {{ min-width: 0; }}
.toc {{
  position: sticky;
  top: 18px;
  max-height: calc(100vh - 36px);
  overflow: auto;
  padding: 12px;
  background: rgba(255, 255, 255, 0.78);
  border: 1px solid var(--line);
  border-radius: 8px;
}}
.toc-title {{
  margin: 0 0 8px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 700;
  text-transform: uppercase;
}}
.toc a {{
  display: block;
  padding: 7px 8px;
  border-radius: 6px;
  color: #344045;
  font-size: 13px;
  line-height: 1.25;
  text-decoration: none;
}}
.toc a:hover, .toc a:focus {{
  background: var(--accent-soft);
  color: var(--accent);
  outline: none;
}}
section {{
  margin: 0 0 28px;
  scroll-margin-top: 18px;
}}
section:target > h2 {{ color: var(--accent); }}
h2 {{ margin: 0 0 12px; font-size: 22px; }}
h3 {{ margin: 0 0 8px; font-size: 16px; }}
h4 {{ margin: 16px 0 8px; font-size: 14px; }}
.group-heading {{ margin: 18px 0 10px; color: var(--accent); }}
.doc-group, .document-evidence-group, .subsection {{ margin: 0 0 18px; }}
.doc-group-heading {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  color: var(--accent);
  border-bottom: 1px solid var(--line);
  padding-bottom: 6px;
}}
.doc-group-heading span {{
  color: var(--muted);
  font-size: 12px;
  font-weight: 500;
  white-space: nowrap;
}}
.overview {{
  display: grid;
  gap: 10px;
  margin: 0 0 12px;
}}
.overview-row {{
  display: grid;
  gap: 10px;
}}
.overview-row-1, .overview-row-3 {{
  grid-template-columns: repeat(3, minmax(0, 1fr));
}}
.overview-row-2 {{
  grid-template-columns: repeat(2, minmax(0, 1fr));
}}
.overview-row-4 {{
  grid-template-columns: repeat(auto-fit, minmax(170px, 1fr));
}}
.overview-card, .evidence-card {{
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
}}
.overview-card {{ margin: 0; }}
dt {{ color: var(--muted); font-size: 12px; text-transform: uppercase; }}
dd {{ margin: 3px 0 0; font-weight: 650; }}
.grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 10px;
}}
.record-id {{ color: var(--muted); font-size: 12px; margin-bottom: 5px; }}
.meta {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }}
.meta span, .source {{
  display: inline-flex;
  align-items: center;
  min-height: 22px;
  padding: 2px 7px;
  border-radius: 999px;
  background: var(--accent-soft);
  color: var(--accent);
  font-size: 12px;
}}
.meta b {{ font-weight: 700; }}
.raw {{ margin: 8px 0; color: #2f373b; }}
.notes {{ color: var(--muted); }}
.empty {{ margin: 0 0 12px; color: var(--muted); }}
.sources {{ display: flex; flex-wrap: wrap; gap: 5px; margin-top: 10px; }}
table {{
  width: 100%;
  border-collapse: collapse;
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  overflow: hidden;
}}
th, td {{
  padding: 9px 10px;
  border-bottom: 1px solid var(--line);
  text-align: left;
  vertical-align: top;
  font-size: 14px;
}}
th {{ color: var(--muted); font-size: 12px; text-transform: uppercase; background: #fbfbf9; }}
tr:last-child td {{ border-bottom: 0; }}
@media (max-width: 720px) {{
  main.report-shell {{
    display: block;
    padding: 16px;
  }}
  .toc {{
    position: static;
    display: flex;
    gap: 6px;
    max-height: none;
    overflow-x: auto;
    margin: 0 0 18px;
    padding: 10px;
  }}
  .toc-title {{ display: none; }}
  .toc a {{
    flex: 0 0 auto;
    white-space: nowrap;
    border: 1px solid var(--line);
    background: var(--panel);
  }}
  .overview-row {{
    grid-template-columns: 1fr;
  }}
  table {{ display: block; overflow-x: auto; }}
}}
</style>
</head>
<body>
<header>
  <h1>Disclosure Evidence Report</h1>
  <p class="subtitle">{escape(title)} | {escape(stats)}{f" | Generated {generated}" if generated else ""}</p>
</header>
<main class="report-shell">
{toc}
<div class="report-content">
{body}
</div>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_path", type=Path, help="Path to property_evidence.json")
    parser.add_argument(
        "html_path",
        type=Path,
        nargs="?",
        default=Path("property_evidence_report.html"),
        help="Output HTML path",
    )
    args = parser.parse_args()
    data = load_json(args.json_path)
    html = render_html(data)
    args.html_path.write_text(html, encoding="utf-8")
    print(f"Wrote {args.html_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
