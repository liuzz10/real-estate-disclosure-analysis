#!/usr/bin/env python3
"""Render Hatch Home Layer 2 category analysis HTML from property_evidence.json."""

from __future__ import annotations

import argparse
import json
import re
from collections import defaultdict
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

from analysis_model import (  # noqa: F401  (shared Layer 2 analysis semantics)
    ALL_REPAIR_SIGNALS,
    ALL_STATUSES,
    ALL_STRENGTHS,
    AMOUNT_KIND_ORDER,
    CATEGORY_TO_SECTION,
    DEFAULT_SECTION,
    DOCUMENTED_TYPES,
    GENERIC_SUBCATEGORY_VALUES,
    PROFESSIONAL_TYPES,
    SCHEMA_VERSION,
    SECTION_DEFS,
    SECTION_LABELS,
    SECTION_ORDER,
    SIGNAL_AUTHORIZED,
    SIGNAL_COMPLETED,
    SIGNAL_NONE,
    SIGNAL_NOT_APPLICABLE,
    SIGNAL_QUOTED,
    SIGNAL_RECOMMENDED,
    STATUS_FAVORABLE,
    STATUS_NEUTRAL,
    STATUS_NOTABLE,
    STATUS_NOT_APPLICABLE,
    STATUS_SIGNIFICANT,
    STATUS_UNRESOLVED,
    STRENGTH_LIMITED,
    STRENGTH_MIXED,
    STRENGTH_MODERATE,
    STRENGTH_STRONG,
    amount_kind,
    amount_kind_label,
    build_analysis,
    classification_values,
    concern_tier,
    evidence_strength,
    format_money,
    has_repair_recommendation,
    is_favorable_record,
    is_material_concern_record,
    is_pass_or_completion_record,
    is_professional,
    is_seller_no_awareness,
    is_seller_report,
    TONE_ATTENTION,
    TONE_CONCERN,
    TONE_CONTEXT,
    TONE_FAVORABLE,
    TONE_LABELS,
    TONE_MIXED,
    group_tone,
    record_bucket,
    record_search_text,
    section_for_category as _section_for_category,
    repair_signal_label,
    section_for_category,
    statement_type,
    status_label,
    status_slug,
    strength_label,
)

# External/document-context categories rendered outside the house.
# Left rail = record-type categories, right rail = external context.
EXTERNAL_RECORD_SECTIONS = {
    "permits_renovations",
    "hoa",
    "property_identity_mls",
}

ACRONYM_LABELS = {
    "Adu": "ADU",
    "Apn": "APN",
    "Cc Rs": "CC&Rs",
    "Ccrs": "CC&Rs",
    "Crs": "CRS",
    "Gfci": "GFCI",
    "Heloc": "HELOC",
    "Hoa": "HOA",
    "Hvac": "HVAC",
    "Mls": "MLS",
    "Nhd": "NHD",
    "Ppa": "PPA",
    "Pto": "PTO",
    "R22": "R-22",
    "Tpr": "TPR",
    "Ucc": "UCC",
    "Wdo": "WDO",
}
EXTERNAL_QUALITY_SECTIONS = {
    "title_liens_taxes",
    "hoa",
    "hazards_environmental",
    "permits_renovations",
    "property_identity_mls",
    "other",
}
ROOF_QUALITY_SECTIONS = {"roof_attic", "solar"}
REPORT_GUIDE_CARDS: list[dict[str, Any]] = [
    {
        "title": "Status Colors",
        "lines": [
            {"label": "Significant Concern", "text": "documents establish a materially adverse condition.", "swatch": "swatch-significant"},
            {"label": "Notable", "text": "matters to a buyer but is not itself a significant concern.", "swatch": "swatch-notable"},
            {"label": "Unresolved", "text": "sources differ or a needed confirmation is not in the package.", "swatch": "swatch-unresolved"},
            {"label": "Favorable", "text": "affirmative evidence of a favorable or completed outcome.", "swatch": "swatch-favorable"},
            {"label": "Neutral / Context", "text": "factual description without positive or negative implication.", "swatch": "swatch-neutral"},
            {"label": "N/A", "text": "the category does not apply to this property.", "swatch": "swatch-na"},
        ],
        "note": "Status describes the documents, not a property rating or inspection score. Status is shown by the badge on each finding; finding cards themselves are a uniform neutral surface. Yellow is not a status: it marks repair / cost evidence, which can appear at any status.",
    },
    {
        "title": "Findings And Counts",
        "lines": [
            {"label": "Finding", "text": "one underlying subject, grouped from related evidence records."},
            {"label": "Findings count", "text": "counts distinct findings, not evidence records."},
            {"label": "Supporting evidence", "text": "how many atomic Layer 1 records back that finding."},
            {"label": "Evidence Strength", "text": "strong, moderate, limited, or mixed source support."},
            {"label": "Repair / Cost Evidence", "text": "what the documents establish about repair status, such as quoted or authorized.", "swatch": "swatch-repair"},
            {"label": "Repair Recommended", "text": "a source recommended repair for that specific record.", "swatch": "swatch-repair"},
        ],
        "note": "A category with many small records is not automatically worse than one with a single material finding.",
    },
    {
        "title": "Source Notes",
        "lines": [
            {"label": "Seller statements", "text": "describe seller knowledge, not professional confirmation."},
            {"label": "Certainty", "text": "comes from the source; Confidence is extraction confidence."},
            {"label": "Source Difference", "text": "means sources differ; the report does not decide which is correct."},
            {"label": "Open Questions", "text": "list what the documents do not establish."},
            {"label": "Amounts", "text": "are document-stated values; repair quotes, historical costs, loans, and taxes are kept distinct."},
        ],
        "note": "This report describes evidence only. It contains no recommendations, action plans, or legal conclusions.",
    },
]


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def text(value: Any) -> str:
    if value is None or value == "none":
        return ""
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float)):
        return f"{value:g}"
    if isinstance(value, list):
        return "; ".join(part for part in (text(item) for item in value) if part)
    if isinstance(value, dict):
        if "value" in value and set(value).issubset({"value", "sources", "notes"}):
            rendered = text(value.get("value"))
            note = text(value.get("notes"))
            if rendered and note:
                return f"{rendered} ({note})"
            return rendered or note
        parts = []
        for key, child in value.items():
            if key in {"sources", "related_evidence_ids", "related_amount_ids"}:
                continue
            rendered = text(child)
            if rendered:
                parts.append(f"{humanize(key)}: {rendered}")
        return "; ".join(parts)
    return str(value)


def humanize(value: Any) -> str:
    return str(value).replace("_", " ").strip().title()


def display_label(value: Any) -> str:
    label = humanize(value)
    for source, replacement in ACRONYM_LABELS.items():
        label = re.sub(rf"\b{re.escape(source)}\b", replacement, label)
    label = label.replace("Property Overview", "Property Metadata")
    return label


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    return singular if count == 1 else (plural_form or f"{singular}s")


def verb(count: int, singular: str, plural_form: str) -> str:
    return singular if count == 1 else plural_form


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
    return f"${escape(rendered)}" if currency == "USD" else f"{escape(str(currency))} {escape(rendered)}"


def section_for_category(category: Any) -> str:
    """Map a Layer 1 category to a report section.

    Prefers the analysis `section_index` so the renderer and the emitted JSON
    can never disagree; falls back to the shared taxonomy import.
    """
    mapping = _SECTION_INDEX.get("category_to_section") if _SECTION_INDEX else None
    if mapping:
        return mapping.get(str(category or "").strip().lower(), DEFAULT_SECTION)
    return _section_for_category(category)


def source_label(source: dict[str, Any]) -> str:
    doc = source.get("document_id", "")
    page = source.get("page", "")
    return f"{doc} p. {page}" if page and page != "none" else str(doc)


def render_sources(sources: list[dict[str, Any]]) -> str:
    chips = []
    for source in sources or []:
        if not isinstance(source, dict):
            continue
        title = source.get("file_name", "")
        title_attr = f' title="{escape(str(title))}"' if title else ""
        chips.append(f"<span class=\"source\"{title_attr}>{escape(source_label(source))}</span>")
    return " ".join(chips)


def chip(label: str, value: Any) -> str:
    rendered = text(value)
    if not rendered:
        return ""
    slug = re.sub(r"[^a-z0-9]+", "-", label.lower()).strip("-")
    return f"<span class=\"tag tag-{escape(slug)}\"><b>{escape(label)}:</b> {escape(rendered)}</span>"


def overview_card(prop: dict[str, Any], key: str, label: str) -> str:
    rendered = text(prop.get(key))
    if not rendered:
        return ""
    return f"<dl class=\"overview-card\"><dt>{escape(label)}</dt><dd>{escape(rendered)}</dd></dl>"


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


def render_guide_line(line: dict[str, str]) -> str:
    swatch = ""
    if line.get("swatch"):
        swatch = f"<span class=\"swatch {escape(line['swatch'])}\"></span>"
    label = text(line.get("label"))
    body = escape(text(line.get("text")))
    if not label:
        return f"<p>{swatch}{body}</p>"
    separator = text(line.get("separator")) or ": "
    return f"<p>{swatch}<b>{escape(label)}</b>{escape(separator)}{body}</p>"


def render_report_guide() -> str:
    cards = []
    for card in REPORT_GUIDE_CARDS:
        lines = "".join(render_guide_line(line) for line in card.get("lines", []))
        note = text(card.get("note"))
        if note:
            lines += f"<p class=\"guide-note\">{escape(note)}</p>"
        cards.append(
            "<div class=\"guide-card\">"
            f"<h3>{escape(text(card.get('title')))}</h3>"
            f"{lines}"
            "</div>"
        )
    return f"<div class=\"guide-grid\">{''.join(cards)}</div>"


def render_section(section_id: str, title: str, body: str) -> str:
    return f"<section id=\"{escape(section_id)}\"><h2>{escape(title)}</h2>{body}</section>"


def render_toc(sections: list[tuple[str, str, str, dict[str, Any] | None]]) -> str:
    """Directory with a status dot per category instead of an issue count."""
    links = []
    for section_id, label, _, category in sections:
        badge = "<span class=\"toc-badge-slot\" aria-hidden=\"true\"></span>"
        aria_label = label
        if category:
            status = category["status"]
            aria_label = f"{label}, {status_label(status)}"
            badge = (
                f"<span class=\"toc-dot toc-dot-{status_slug(status)}\" "
                f"title=\"{escape(status_label(status))}\"></span>"
            )
        links.append(
            f"<a href=\"#{escape(section_id)}\" aria-label=\"{escape(aria_label)}\">"
            f"<span class=\"toc-label\">{escape(label)}</span>"
            f"{badge}"
            "</a>"
        )
    return (
        "<nav class=\"toc\" aria-label=\"Report sections\">"
        "<div class=\"toc-title\">Sections</div>"
        f"{''.join(links)}"
        "</nav>"
    )


def sentence_case(value: str) -> str:
    value = value.strip()
    if not value:
        return value
    return value[0].upper() + value[1:]


# Layer 2 presentation tables for the package being rendered, populated once
# per render from the analysis. Held module-level so lookups need not be
# threaded through every nested render helper.
#
# The renderer reads these; it never re-derives what they contain. Tone,
# bucket, repair flag, amount kind, and section assignment are semantic
# judgements that belong to analysis_model, and a second implementation here
# would eventually disagree with the JSON and the HTML would drift apart.
_EVIDENCE_DISPLAY: dict[str, Any] = {}
_AMOUNT_DISPLAY: dict[str, Any] = {}
_SECTION_INDEX: dict[str, Any] = {}


def set_display_tables(analysis: dict[str, Any] | None) -> None:
    for table, key in (
        (_EVIDENCE_DISPLAY, "evidence_display"),
        (_AMOUNT_DISPLAY, "amount_display"),
        (_SECTION_INDEX, "section_index"),
    ):
        table.clear()
        if analysis:
            table.update(analysis.get(key) or {})


def set_evidence_display(display: dict[str, Any] | None) -> None:
    """Back-compat shim for callers that only have the evidence table."""
    _EVIDENCE_DISPLAY.clear()
    if display:
        _EVIDENCE_DISPLAY.update(display)


def evidence_view(record: dict[str, Any]) -> dict[str, Any]:
    """The analysis-derived presentation values for one evidence record."""
    return _EVIDENCE_DISPLAY.get(text(record.get("evidence_id"))) or {}


def amount_view(item: dict[str, Any]) -> dict[str, Any]:
    """The analysis-derived presentation values for one amount."""
    return _AMOUNT_DISPLAY.get(text(item.get("amount_id"))) or {}


def evidence_heading(record: dict[str, Any], display: dict[str, Any] | None = None) -> str:
    """Look up the Layer 2 heading for an evidence record.

    Heading text is derived in analysis_model (`evidence_display`) so the
    renderer holds no property-specific rewrite rules. The fallback is the
    raw Layer 1 fact, never a hand-written string.
    """
    evidence_id = text(record.get("evidence_id"))
    table = display if display is not None else _EVIDENCE_DISPLAY
    if table:
        heading = text((table.get(evidence_id) or {}).get("heading"))
        if heading:
            return heading
    return compact_space(
        text(record.get("normalized_fact") or record.get("raw_source_text") or evidence_id)
    )


def classifications(record: dict[str, Any]) -> list[str]:
    values = []
    for item in record.get("source_classifications", []) or []:
        if not isinstance(item, dict):
            continue
        scheme = text(item.get("scheme"))
        value = text(item.get("value"))
        if scheme and value:
            values.append(f"{humanize(scheme)}: {value}")
        elif value:
            values.append(value)
    return values


def compact_space(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def sentence_label(value: Any, max_len: int = 160) -> str:
    rendered = compact_space(text(value))
    rendered = rendered.rstrip(".")
    if len(rendered) <= max_len:
        return rendered
    clipped = rendered[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:.")
    return f"{clipped}..."


def record_label(record: dict[str, Any]) -> str:
    return sentence_label(record.get("normalized_fact") or record.get("raw_source_text") or record.get("evidence_id"))


def unique_labels(labels: list[str], max_items: int = 5) -> tuple[list[str], int]:
    seen = set()
    result = []
    for label in labels:
        label = sentence_label(label)
        key = label.lower()
        if not label or key in seen:
            continue
        seen.add(key)
        result.append(label)
        if len(result) >= max_items:
            break
    remaining = max(0, len([label for label in labels if label]) - len(result))
    return result, remaining


def label_series(labels: list[str], max_items: int = 5) -> str:
    shown, remaining = unique_labels(labels, max_items=max_items)
    if not shown:
        return ""
    rendered = "; ".join(shown)
    if remaining:
        rendered += f"; plus {remaining} more"
    return rendered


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
    parts.extend(classifications(record))
    return text(parts).lower()


def is_concern_record(record: dict[str, Any]) -> bool:
    """Read the analysis verdict; never re-classify the record here."""
    return record_tone(record) == TONE_CONCERN


def one_sentence(value: Any, max_len: int | None = None) -> str:
    rendered = compact_space(text(value)).strip(" ;")
    rendered = re.split(r"(?<=[.!?])\s+", rendered, maxsplit=1)[0].strip()
    rendered = re.sub(r"\bitems?\s+[0-9A-Z](?:[0-9A-Z]|[,\-\s])+", "listed items ", rendered)
    rendered = compact_space(rendered)
    rendered = rendered.rstrip(".;")
    if max_len is None or len(rendered) <= max_len:
        return rendered
    clipped = rendered[: max_len - 1].rsplit(" ", 1)[0].rstrip(",;:.")
    return f"{clipped}..."


def summary_refs(refs: list[str]) -> str:
    """Render every evidence reference a statement cites.

    Deliberately uncapped: a citation list that silently drops references
    breaks source traceability, which is the point of showing IDs at all. The
    chips flow inline and wrap, so any number of them lays out safely.
    """
    clean_refs = []
    seen = set()
    for ref in refs:
        ref_text = text(ref).strip()
        if not ref_text or not ref_text.upper().startswith("EV-") or ref_text in seen:
            continue
        seen.add(ref_text)
        clean_refs.append(ref_text)
    if not clean_refs:
        return ""
    links = "".join(
        f"<a class=\"summary-ref\" href=\"#evidence-{escape(ref)}\">{escape(ref)}</a>"
        for ref in clean_refs
    )
    return f"<sup class=\"summary-refs\" aria-label=\"Evidence references\">{links}</sup>"


def make_summary_item(value: Any, refs: list[str] | None = None, max_len: int | None = None) -> dict[str, Any] | None:
    rendered = one_sentence(value, max_len=max_len)
    if not rendered:
        return None
    return {"text": rendered, "refs": refs or []}


def evidence_refs_from_item(item: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    for key in ["evidence_ids", "related_evidence_ids", "referenced_by"]:
        raw_refs = item.get(key, [])
        if isinstance(raw_refs, str):
            raw_refs = [raw_refs]
        refs.extend(text(ref) for ref in raw_refs if text(ref).upper().startswith("EV-"))
    return refs


def status_badge(status: str, extra_class: str = "") -> str:
    classes = f"status-badge status-{status_slug(status)}"
    if extra_class:
        classes += f" {extra_class}"
    return f"<span class=\"{classes}\">{escape(status_label(status))}</span>"


def strength_badge(value: str) -> str:
    return f"<span class=\"strength-badge strength-{escape(value)}\">{escape(strength_label(value))}</span>"


def render_signal_chip(display: str, signal: str) -> str:
    if signal in {SIGNAL_NONE, SIGNAL_NOT_APPLICABLE}:
        return ""
    return (
        f"<span class=\"signal-chip signal-{escape(signal.replace('_', '-'))}\">"
        f"<span class=\"signal-chip-label\">Repair / Cost Evidence</span>"
        f"<span class=\"signal-chip-value\">{escape(display)}</span>"
        "</span>"
    )


def render_status_strip(category: dict[str, Any]) -> str:
    """Category-level status strip. Replaces the former star score cards."""
    items = [
        "<div class=\"status-strip-item\">"
        "<span class=\"status-strip-label\">Status</span>"
        f"{status_badge(category['status'])}"
        "</div>"
    ]
    if category["status"] != STATUS_NOT_APPLICABLE:
        count = category["finding_count"]
        supporting = category["supporting_evidence_count"]
        items.append(
            "<div class=\"status-strip-item\">"
            "<span class=\"status-strip-label\">Findings</span>"
            f"<span class=\"status-strip-value\">{count}</span>"
            f"<small>{supporting} supporting evidence</small>"
            "</div>"
        )
        items.append(
            "<div class=\"status-strip-item\">"
            "<span class=\"status-strip-label\">Evidence Strength</span>"
            f"{strength_badge(category['evidence_strength'])}"
            "</div>"
        )
        if category["repair_cost_signal"] not in {SIGNAL_NONE, SIGNAL_NOT_APPLICABLE}:
            items.append(
                "<div class=\"status-strip-item\">"
                "<span class=\"status-strip-label\">Repair / Cost Evidence</span>"
                f"<span class=\"status-strip-value status-strip-signal\">{escape(category['repair_cost_display'])}</span>"
                "</div>"
            )
    return "<div class=\"status-strip\">" + "".join(items) + "</div>"


def render_quality_node(item: dict[str, Any]) -> str:
    """Overview card: name, analytical status, finding count or phrase."""
    status = item["status"]
    lines = []
    phrase = item.get("phrase", "")
    if phrase:
        lines.append(f"<small>{escape(phrase)}</small>")
    amount_item = item.get("headline_amount")
    if amount_item and status in {STATUS_SIGNIFICANT, STATUS_NOTABLE, STATUS_UNRESOLVED}:
        amount_text = format_money(amount_item.get("amount"), amount_item.get("currency", "USD"))
        lines.append(f"<small class=\"quality-node-amount\">{escape(amount_text)} quoted work</small>")

    aria_parts = [item["label"], status_label(status)]
    if phrase:
        aria_parts.append(phrase)
    return (
        f"<a class=\"quality-node quality-status-{status_slug(status)}\" href=\"#{escape(item['key'])}\" "
        f"aria-label=\"{escape(', '.join(aria_parts))}\">"
        f"<span class=\"quality-node-title\">{escape(item['label'])}</span>"
        f"<span class=\"quality-node-status\">{escape(status_label(status))}</span>"
        f"<span class=\"quality-node-stats\">{''.join(lines)}</span>"
        "</a>"
    )


def render_quality_rail(title: str, items: list[dict[str, Any]]) -> str:
    if not items:
        return "<div class=\"quality-rail quality-rail-empty\" aria-hidden=\"true\"></div>"
    nodes = "".join(render_quality_node(item) for item in items)
    return (
        "<div class=\"quality-rail\">"
        f"<p>{escape(title)}</p>"
        f"{nodes}"
        "</div>"
    )


def render_property_quality(items: list[dict[str, Any]], synthesis: str = "") -> str:
    if not items:
        return "<p class=\"empty\">No category sections have evidence to summarize.</p>"

    roof_items = [item for item in items if item["key"] in ROOF_QUALITY_SECTIONS]
    house_items = [
        item
        for item in items
        if item["key"] not in EXTERNAL_QUALITY_SECTIONS and item["key"] not in ROOF_QUALITY_SECTIONS
    ]
    external_items = [item for item in items if item["key"] in EXTERNAL_QUALITY_SECTIONS]
    left_external = [item for item in external_items if item["key"] in EXTERNAL_RECORD_SECTIONS]
    right_external = [item for item in external_items if item["key"] not in EXTERNAL_RECORD_SECTIONS]

    roof_nodes = "".join(render_quality_node(item) for item in roof_items)
    house_nodes = "".join(render_quality_node(item) for item in house_items)
    synthesis_html = f"<p class=\"quality-synthesis\">{escape(synthesis)}</p>" if synthesis else ""

    return (
        "<div class=\"quality-overview\">"
        f"{synthesis_html}"
        "<div class=\"quality-map\" aria-label=\"Property quality overview map\">"
        f"{render_quality_rail('External records', left_external)}"
        "<div class=\"house-map\">"
        "<div class=\"house-roof-shape\" aria-hidden=\"true\"></div>"
        f"<div class=\"house-roof-nodes\">{roof_nodes}</div>"
        f"<div class=\"house-body\">{house_nodes}</div>"
        "</div>"
        f"{render_quality_rail('External context', right_external)}"
        "</div>"
        f"{render_quality_legend()}"
        "</div>"
    )


def render_quality_legend() -> str:
    entries = "".join(
        f"<span class=\"legend-item\">"
        f"<span class=\"legend-swatch legend-{status_slug(status)}\" aria-hidden=\"true\"></span>"
        f"{escape(status_label(status))}</span>"
        for status in [STATUS_SIGNIFICANT, STATUS_NOTABLE, STATUS_UNRESOLVED, STATUS_FAVORABLE, STATUS_NEUTRAL, STATUS_NOT_APPLICABLE]
    )
    return (
        "<div class=\"quality-legend\">"
        f"{entries}"
        "<span class=\"legend-note\">Status reflects what the documents establish, not a property rating.</span>"
        "</div>"
    )


# Tone slug -> CSS class and badge slug. Presentation mapping only; which
# tone a record has is decided by analysis_model.
TONE_CARD_CLASS = {
    TONE_CONCERN: "evidence-concern",
    TONE_ATTENTION: "evidence-attention",
    TONE_FAVORABLE: "evidence-favorable",
    TONE_CONTEXT: "evidence-neutral",
    TONE_MIXED: "evidence-neutral",
}
TONE_BADGE_SLUG = {
    TONE_CONCERN: "issue",
    TONE_ATTENTION: "attention",
    TONE_FAVORABLE: "favorable",
    TONE_CONTEXT: "context",
    TONE_MIXED: "mixed",
}


def record_tone(record: dict[str, Any]) -> str:
    return text(evidence_view(record).get("tone")) or TONE_CONTEXT


def evidence_card_tone(record: dict[str, Any]) -> str:
    return TONE_CARD_CLASS.get(record_tone(record), "evidence-neutral")


def evidence_tone_label(record: dict[str, Any]) -> tuple[str, str]:
    tone = record_tone(record)
    label = text(evidence_view(record).get("tone_label")) or TONE_LABELS.get(tone, "Context")
    return label, TONE_BADGE_SLUG.get(tone, "context")


def evidence_group_tone(records: list[dict[str, Any]]) -> tuple[str, str]:
    tone = group_tone(record_tone(record) for record in records)
    return TONE_LABELS.get(tone, "Context"), TONE_BADGE_SLUG.get(tone, "context")


# Evidence ids that have already been given an HTML anchor in the document being
# built. A record can legitimately render more than once -- Key Findings previews
# cards that also appear under their own category, and a category holding records
# analyzed elsewhere shows them again in its own grid -- but an HTML id must be
# unique for a fragment link to resolve. Only the first render wins the anchor.
_ANCHORED_EVIDENCE_IDS: set[str] = set()


def render_evidence_card(record: dict[str, Any], anchored: bool = True) -> str:
    """One evidence card. anchored=False forces a repeat to carry no id."""
    primary_meta = [
        chip("Type", record.get("statement_type")),
        chip("Reported By", record.get("reported_by")),
        chip("Response", record.get("claim_response")),
        chip("Certainty", record.get("claim_certainty")),
        chip("Confidence", record.get("extraction_confidence")),
    ]
    secondary_meta = [
        chip("Location", record.get("location")),
    ]
    class_text = "; ".join(classifications(record))
    if class_text:
        secondary_meta.append(chip("Source Class", class_text))

    details = []
    for key, label in [
        ("amount", "Amount"),
        ("recommendation", "Source Recommendation"),
        ("permit_number", "Permit"),
        ("permit_status", "Permit Status"),
        ("permit_scope", "Permit Scope"),
        ("permit_final_date", "Permit Final"),
    ]:
        value = money(record.get(key), record.get("currency", "USD")) if key == "amount" else text(record.get(key))
        if value:
            details.append(f"<b>{escape(label)}:</b> {value if key == 'amount' else escape(value)}")

    details_html = (
        "<div class=\"evidence-details\">"
        + "".join(f"<p class=\"detail-line\">{detail}</p>" for detail in details)
        + "</div>"
        if details
        else ""
    )
    notes = text(record.get("notes"))
    notes_html = f"<p class=\"notes\">{escape(notes)}</p>" if notes else ""
    card_class = f"evidence-card {evidence_card_tone(record)}"
    tone_label, tone_slug = evidence_tone_label(record)
    labels = [
        f"<span class=\"record-tone record-tone-{escape(tone_slug)}\">{escape(tone_label)}</span>"
    ]
    if evidence_view(record).get("repair_recommended"):
        labels.append("<span class=\"record-repair-label\">Repair Recommended</span>")
    labels_html = f"<div class=\"record-labels\">{''.join(labels)}</div>"
    raw = text(record.get("raw_source_text"))
    raw_html = (
        f"<p class=\"raw\"><span>Source excerpt:</span> {escape(raw)}</p>"
        if raw
        else ""
    )
    primary_meta_html = "".join(item for item in primary_meta if item)
    secondary_meta_html = "".join(item for item in secondary_meta if item)
    footer_chips_html = primary_meta_html + secondary_meta_html + render_sources(record.get("sources", []))
    footer_html = f"<div class=\"evidence-footer meta\">{footer_chips_html}</div>" if footer_chips_html else ""
    evidence_id = text(record.get("evidence_id")) or "unknown"
    # First render of a record wins the anchor; later repeats are id-free so a
    # citation link never has two candidate targets.
    if anchored and evidence_id not in _ANCHORED_EVIDENCE_IDS:
        _ANCHORED_EVIDENCE_IDS.add(evidence_id)
        id_attr = f" id=\"evidence-{esc(evidence_id)}\""
    else:
        id_attr = ""
    return (
        f"<article{id_attr} class=\"{card_class}\">"
        "<div class=\"record-top\">"
        f"{labels_html}"
        f"<span class=\"record-id\">{esc(record.get('evidence_id'))}</span>"
        "</div>"
        f"<h3>{escape(evidence_heading(record))}</h3>"
        f"{raw_html}"
        f"{details_html}{notes_html}"
        f"{footer_html}"
        "</article>"
    )


def meaningful_subcategory(record: dict[str, Any]) -> str:
    value = text(record.get("subcategory")).strip()
    return "" if value.lower() in GENERIC_SUBCATEGORY_VALUES else value


def render_evidence_grid(records: list[dict[str, Any]]) -> str:
    cards = "".join(render_evidence_card(record) for record in records)
    return f"<div class=\"grid\">{cards}</div>" if cards else ""


def render_evidence_cluster(title: str, records: list[dict[str, Any]]) -> str:
    count = len(records)
    tone_label, tone_slug = evidence_group_tone(records)
    return (
        f"<div class=\"evidence-cluster evidence-cluster-{escape(tone_slug)}\">"
        "<div class=\"evidence-cluster-heading\">"
        "<div class=\"evidence-cluster-title\">"
        f"<span class=\"group-badge group-badge-{escape(tone_slug)}\">{escape(tone_label)}</span>"
        f"<h4>{escape(title)}</h4>"
        "</div>"
        f"<span class=\"record-count\">{count} {escape(plural(count, 'record'))}</span>"
        "</div>"
        f"{render_evidence_grid(records)}"
        "</div>"
    )


def render_evidence_records(records: list[dict[str, Any]]) -> str:
    if not records:
        return "<p class=\"empty\">No evidence records assigned to this category.</p>"

    grouped: dict[str, list[dict[str, Any]]] = {}
    ungrouped = []
    for record in records:
        subcategory = meaningful_subcategory(record)
        if not subcategory:
            ungrouped.append(record)
            continue
        grouped.setdefault(subcategory, []).append(record)

    if not grouped:
        return render_evidence_grid(records)

    blocks = [
        render_evidence_cluster(display_label(subcategory), subcategory_records)
        for subcategory, subcategory_records in grouped.items()
    ]
    if ungrouped:
        blocks.append(f"<div class=\"evidence-ungrouped\">{render_evidence_grid(ungrouped)}</div>")
    return "".join(blocks)


def render_table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return ""
    head = "".join(f"<th>{escape(header)}</th>" for header in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def is_itemized_amount(item: dict[str, Any]) -> bool:
    scope = str(item.get("scope_relationship", "")).strip().lower()
    parent = text(item.get("parent_amount_id"))
    return item.get("included_in_parent") is True or bool(parent) or "line_item" in scope


def amount_scope_label(item: dict[str, Any]) -> str:
    scope = text(item.get("scope_relationship"))
    included = item.get("included_in_parent") is True
    if is_itemized_amount(item):
        return f"{scope or 'line item'}{' / included in parent' if included else ''}"
    return scope or "standalone"


def amount_rows(items: list[dict[str, Any]]) -> list[list[str]]:
    rows = []
    for item in items:
        rows.append([
            esc(item.get("amount_id")),
            esc(item.get("description")),
            money(item.get("amount"), item.get("currency", "USD")),
            esc(item.get("financial_status") or item.get("amount_type")),
            escape(amount_scope_label(item)),
            esc(item.get("parent_amount_id")),
            render_sources(item.get("sources", [])),
            esc(item.get("notes")),
        ])
    return rows


def render_amount_group(title: str, items: list[dict[str, Any]], note: str = "") -> str:
    if not items:
        return ""
    note_html = f"<p class=\"amount-note\">{escape(note)}</p>" if note else ""
    table = render_table(
        ["ID", "Description", "Amount", "Status", "Scope", "Parent", "Source", "Notes"],
        amount_rows(items),
    )
    return f"<div class=\"amount-group\"><h4 class=\"amount-group-title\">{escape(title)}</h4>{note_html}{table}</div>"


def render_amounts(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    primary = [item for item in items if not is_itemized_amount(item)]
    itemized = [item for item in items if is_itemized_amount(item)]

    # Buyer-facing distinction: never merge unrelated dollar values.
    kind_cards = ""
    if primary:
        by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for item in primary:
            by_kind[text(amount_view(item).get("kind")) or "other"].append(item)
        cards = []
        for kind in AMOUNT_KIND_ORDER:
            for item in by_kind.get(kind, []):
                amount_text = money(item.get("amount"), item.get("currency", "USD"))
                if not amount_text:
                    continue
                cards.append(
                    f"<div class=\"amount-card amount-kind-{escape(kind.replace('_', '-'))}\">"
                    f"<b>{amount_text}</b>"
                    f"<span class=\"amount-card-kind\">{escape(text(amount_view(item).get('kind_label')))}</span>"
                    f"<small>{escape(one_sentence(item.get('description')))}</small>"
                    "</div>"
                )
        if cards:
            kind_cards = (
                "<div class=\"amount-cards\">" + "".join(cards) + "</div>"
                "<p class=\"amount-note\">Each amount is shown as stated in its source document. "
                "These values are different kinds of amounts and are not combined into a single total.</p>"
            )

    blocks = [
        kind_cards,
        render_amount_group("Totals / Standalone Amounts", primary),
        render_amount_group(
            "Itemized Amounts",
            itemized,
            "These line items may be included in a parent total. Use the Parent and Scope columns to avoid double-counting.",
        ),
    ]
    return "".join(block for block in blocks if block)


def render_repairs(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        costs = []
        for key, label in [("quoted_cost", "Quoted"), ("contracted_cost", "Contracted"), ("paid_cost", "Paid")]:
            rendered = money(item.get(key)) or text(item.get(key))
            if rendered:
                costs.append(f"{label}: {rendered}")
        rows.append([
            esc(item.get("repair_id")),
            esc(item.get("description")),
            esc(item.get("completion_status")),
            esc(item.get("event_date")),
            escape("; ".join(costs)),
            escape(", ".join(str(x) for x in item.get("related_evidence_ids", []))),
            render_sources(item.get("sources", [])),
        ])
    return render_table(["ID", "Description", "Status", "Date", "Costs", "Evidence", "Source"], rows)


def render_components(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        details = []
        for key in ["manufacturer", "model", "serial_number", "fuel_type", "age", "installation_date"]:
            rendered = text(item.get(key))
            if rendered:
                details.append(f"{humanize(key)}: {rendered}")
        rows.append([
            esc(item.get("component_id")),
            esc(item.get("component")),
            esc(item.get("location")),
            escape("; ".join(details)),
            escape(", ".join(str(x) for x in item.get("related_evidence_ids", []))),
            render_sources(item.get("sources", [])),
        ])
    return render_table(["ID", "Component", "Location", "Details", "Evidence", "Source"], rows)


def render_differences(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        rows.append([
            esc(item.get("difference_id")),
            esc(item.get("topic")),
            esc(item.get("difference_type")),
            esc(item.get("summary")),
            escape(", ".join(str(x) for x in item.get("evidence_ids", []))),
        ])
    return render_table(["ID", "Topic", "Type", "Summary", "Evidence"], rows)


def render_missing(items: list[dict[str, Any]]) -> str:
    rows = []
    for item in items:
        rows.append([
            esc(item.get("missing_id")),
            esc(item.get("missing_type")),
            esc(item.get("description")),
            esc(item.get("expectation_basis")),
            escape(", ".join(str(x) for x in item.get("referenced_by", []))),
        ])
    return render_table(["ID", "Type", "Description", "Expectation Basis", "Referenced By"], rows)


def evidence_ids_for_section(records: list[dict[str, Any]]) -> set[str]:
    return {str(record.get("evidence_id")) for record in records if record.get("evidence_id")}


def source_sections(item: dict[str, Any], documents_by_id: dict[str, dict[str, Any]]) -> set[str]:
    sections = set()
    for source in item.get("sources", []) or []:
        if not isinstance(source, dict):
            continue
        doc_id = str(source.get("document_id", ""))
        doc = documents_by_id.get(doc_id, {})
        for key in ["document_type", "file_name", "title"]:
            value = str(doc.get(key, "")).lower()
            if "solar" in value:
                sections.add("solar")
            if "permit" in value:
                sections.add("permits_renovations")
            if "title" in value or "prelim" in value or "deed" in value:
                sections.add("title_liens_taxes")
            if "hoa" in value:
                sections.add("hoa")
            if "nhd" in value or "hazard" in value or "earthquake" in value or "wildfire" in value:
                sections.add("hazards_environmental")
    return sections


def group_records(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        grouped[section_for_category(record.get("category"))].append(record)
    return grouped


def group_amounts(amounts: list[dict[str, Any]], documents_by_id: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in amounts:
        sections = {section_for_category(item.get("category"))} | source_sections(item, documents_by_id)
        for section in sections:
            grouped[section].append(item)
    return grouped


def group_by_related_evidence(
    items: list[dict[str, Any]],
    records_by_id: dict[str, dict[str, Any]],
    documents_by_id: dict[str, dict[str, Any]],
    id_keys: list[str],
    fallback_category_key: str | None = None,
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        sections = set(source_sections(item, documents_by_id))
        for id_key in id_keys:
            value = item.get(id_key, [])
            values = value if isinstance(value, list) else [value]
            for evidence_id in values:
                record = records_by_id.get(str(evidence_id))
                if record:
                    sections.add(section_for_category(record.get("category")))
        if fallback_category_key and item.get(fallback_category_key):
            sections.add(section_for_category(item.get(fallback_category_key)))
        for section in sections or {DEFAULT_SECTION}:
            grouped[section].append(item)
    return grouped


def group_missing(items: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[section_for_category(item.get("category"))].append(item)
    return grouped


def group_differences(items: list[dict[str, Any]], records_by_id: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        sections = set()
        for evidence_id in item.get("evidence_ids", []) or []:
            record = records_by_id.get(str(evidence_id))
            if record:
                sections.add(section_for_category(record.get("category")))
        for section in sections or {DEFAULT_SECTION}:
            grouped[section].append(item)
    return grouped


def summary_for_section(
    label: str,
    records: list[dict[str, Any]],
    repairs: list[dict[str, Any]],
    amounts: list[dict[str, Any]],
    components: list[dict[str, Any]],
    differences: list[dict[str, Any]],
    missing: list[dict[str, Any]],
) -> str:
    """Placeholder note for a section that carries nothing at all.

    The per-section synthesized summary was removed: it restated the same
    evidence that the finding cards and their drill-downs already show, so the
    reader met every fact twice. Only the empty-section note remains, because
    that is the one case where the section body would otherwise be blank.
    """
    if not any([records, repairs, amounts, components, differences, missing]):
        return (
            "<div class=\"summary\">"
            f"<p>No evidence, structured items, source differences, or missing-information records are assigned to {escape(label)} in the JSON.</p>"
            "</div>"
        )
    return ""


def render_finding_evidence_details(
    finding: dict[str, Any],
    records_by_id: dict[str, dict[str, Any]],
    start_open: bool = True,
    anchored: bool = True,
) -> str:
    """Collapsible drill-down preserving full source traceability."""
    linked = [records_by_id[value] for value in finding["evidence_ids"] if value in records_by_id]
    if not linked:
        return ""
    source_types = [display_label(value) for value in finding.get("source_types", [])]
    count = len(linked)
    # "evidence" is a mass noun: 1 or many, the word does not change.
    summary_text = (
        f"{' + '.join(source_types) if source_types else 'Source evidence'} \u00b7 "
        f"{count} supporting evidence"
    )
    cards = "".join(render_evidence_card(record, anchored=anchored) for record in linked)
    # Inside a category this is now the only path to detailed evidence — the
    # standalone Evidence subsection was removed — so it opens by default.
    # In Key Findings, which exists for a five-second read, the same finding
    # is repeated further down its own category; keep it closed there.
    # The toggle names the action available on click; CSS appends nothing, so
    # the open and closed labels must each read correctly on their own.
    open_attr = " open" if start_open else ""
    toggle = "Hide Evidence" if start_open else "View Evidence"
    return (
        f"<details class=\"finding-evidence\"{open_attr}>"
        "<summary><span class=\"finding-evidence-summary\">"
        "<span class=\"finding-evidence-label\">Evidence</span>"
        f"<span class=\"finding-evidence-meta\">{escape(summary_text)}</span>"
        "</span>"
        f"<span class=\"finding-evidence-toggle\">{toggle}</span></summary>"
        f"<div class=\"grid\">{cards}</div>"
        "</details>"
    )


def render_finding_card(
    finding: dict[str, Any],
    records_by_id: dict[str, dict[str, Any]],
    show_category: bool = True,
    evidence_open: bool = True,
    anchored: bool = True,
) -> str:
    """One finding card.

    anchored=False renders a repeat of a card that also appears under its own
    category. The canonical card keeps the id so "#FND-nnn" cross-references
    resolve to the finding in context rather than to the Key Findings preview.
    """
    status = finding["status"]
    meta = [status_badge(status), strength_badge(finding["evidence_strength"])]
    signal_chip = render_signal_chip(finding["repair_cost_display"], finding["repair_cost_signal"])
    if signal_chip:
        meta.append(signal_chip)

    category_html = ""
    if show_category:
        labels = [SECTION_LABELS.get(finding["primary_section"], "")]
        labels += [SECTION_LABELS.get(key, "") for key in finding.get("related_sections", [])]
        labels = [item for item in labels if item]
        if labels:
            links = " \u00b7 ".join(
                f"<a href=\"#{escape(key)}\">{escape(SECTION_LABELS.get(key, key))}</a>"
                for key in [finding["primary_section"], *finding.get("related_sections", [])]
                if SECTION_LABELS.get(key)
            )
            category_html = f"<p class=\"finding-categories\">{links}</p>"

    refs = summary_refs(finding["evidence_ids"])
    id_attr = f" id=\"{escape(finding['finding_id'])}\"" if anchored else ""
    return (
        f"<article class=\"finding-card\"{id_attr}>"
        "<div class=\"finding-head\">"
        f"<h3>{escape(finding['title'])}</h3>"
        f"<span class=\"finding-id\">{escape(finding['finding_id'])}</span>"
        "</div>"
        f"<div class=\"finding-meta\">{''.join(meta)}</div>"
        f"{category_html}"
        f"<p class=\"finding-summary\">{escape(finding['summary'])}{refs}</p>"
        f"{render_finding_evidence_details(finding, records_by_id, start_open=evidence_open, anchored=anchored)}"
        "</article>"
    )


def render_key_findings(
    analysis: dict[str, Any],
    records_by_id: dict[str, dict[str, Any]],
) -> str:
    key_ids = set(analysis.get("key_finding_ids", []))
    selected = [item for item in analysis["findings"] if item["finding_id"] in key_ids]
    if not selected:
        return "<p class=\"empty\">The evidence does not support a distinct set of material findings.</p>"
    intro = (
        "<p class=\"section-intro\">Each finding groups related evidence records that describe one "
        "underlying subject. Status and evidence strength describe what the documents establish.</p>"
    )
    # Key Findings previews findings that each also render under their own
    # category. The category copy is canonical and owns the anchors.
    cards = "".join(
        render_finding_card(item, records_by_id, evidence_open=False, anchored=False)
        for item in selected
    )
    return f"{intro}<div class=\"finding-list\">{cards}</div>"


def render_open_questions(analysis: dict[str, Any]) -> str:
    questions = analysis.get("open_questions", [])
    if not questions:
        return "<p class=\"empty\">The documents do not identify unresolved or absent confirmations.</p>"
    intro = (
        "<p class=\"section-intro\">These are matters the provided documents do not establish. "
        "This section describes what is unconfirmed; it does not assign follow-up.</p>"
    )
    rows = []
    for item in questions:
        section_key = item.get("section", DEFAULT_SECTION)
        section_html = (
            f"<a class=\"open-question-section\" href=\"#{escape(section_key)}\">"
            f"{escape(SECTION_LABELS.get(section_key, 'Other'))}</a>"
        )
        kind_label = "Source difference" if item["kind"] == "source_difference" else "Not identified in package"
        basis = f"<p class=\"open-question-basis\">{escape(item['basis'])}</p>" if item.get("basis") else ""
        rows.append(
            "<article class=\"open-question\">"
            "<div class=\"open-question-head\">"
            f"<h3>{escape(item.get('topic') or 'Unresolved item')}</h3>"
            f"<span class=\"open-question-kind\">{escape(kind_label)}</span>"
            "</div>"
            f"<p class=\"open-question-text\">{escape(item['description'])}"
            f"{summary_refs(item.get('evidence_ids', []))}</p>"
            f"{basis}"
            f"<div class=\"open-question-foot\">{section_html}</div>"
            "</article>"
        )
    return f"{intro}<div class=\"open-question-list\">{''.join(rows)}</div>"


def render_cross_document_differences(analysis: dict[str, Any]) -> str:
    items = analysis.get("cross_document_differences", [])
    if not items:
        return "<p class=\"empty\">No material cross-document differences are identified.</p>"
    intro = (
        "<p class=\"section-intro\">Sources describe these subjects differently. "
        "This report preserves both statements and does not decide which source is correct.</p>"
    )
    blocks = []
    for item in items:
        details = []
        if item.get("temporal_context"):
            details.append(f"<b>Timing:</b> {escape(item['temporal_context'])}")
        if item.get("basis"):
            details.append(f"<b>Basis:</b> {escape(item['basis'])}")
        if item.get("difference_type"):
            details.append(f"<b>Type:</b> {escape(item['difference_type'])}")
        details_html = "".join(f"<p class=\"detail-line\">{detail}</p>" for detail in details)
        section_links = " \u00b7 ".join(
            f"<a href=\"#{escape(key)}\">{escape(SECTION_LABELS.get(key, key))}</a>"
            for key in item.get("sections", [])
            if SECTION_LABELS.get(key)
        )
        sections_html = (
            f"<p class=\"difference-sections\">{section_links}</p>" if section_links else ""
        )
        blocks.append(
            "<article class=\"difference-block\">"
            f"<h3>{escape(item.get('topic') or 'Source difference')}</h3>"
            f"<p class=\"difference-summary\">{escape(item['summary'])}"
            f"{summary_refs(item.get('evidence_ids', []))}</p>"
            f"{details_html}"
            f"{sections_html}"
            "</article>"
        )
    return f"{intro}<div class=\"difference-list\">{''.join(blocks)}</div>"


def render_report_details(
    evidence_generated: str,
    analysis_generated: str,
    counts: dict[str, Any],
    source_schema_version: str,
) -> str:
    rows = [
        ("Evidence data generated", evidence_generated or "Not stated"),
        ("Analysis generated", analysis_generated),
        ("Layer 1 schema version", source_schema_version or "Not stated"),
        ("Layer 2 analysis version", SCHEMA_VERSION),
        ("Documents analyzed", str(counts.get("documents", 0))),
        ("Evidence records", str(counts.get("evidence_records", 0))),
        ("Layer 2 findings", str(counts.get("findings", 0))),
        ("Document-stated amounts", str(counts.get("quoted_amounts", 0))),
        ("Repair events", str(counts.get("repair_events", 0))),
    ]
    items = "".join(
        f"<div class=\"report-detail\"><span>{escape(label)}</span><b>{escape(value)}</b></div>"
        for label, value in rows
    )
    return f"<div class=\"report-details\">{items}</div>"



def subsection(title: str, body: str) -> str:
    if not body.strip():
        return ""
    return (
        "<div class=\"subsection\">"
        f"<h3 class=\"subsection-label\">{escape(title)}</h3>"
        f"<div class=\"subsection-body\">{body}</div>"
        "</div>"
    )


def render_category_section(
    section_key: str,
    category: dict[str, Any] | None,
    section_findings: list[dict[str, Any]],
    records_by_id: dict[str, dict[str, Any]],
    records: list[dict[str, Any]],
    repairs: list[dict[str, Any]],
    amounts: list[dict[str, Any]],
    components: list[dict[str, Any]],
    differences: list[dict[str, Any]],
    missing: list[dict[str, Any]],
    show_empty: bool,
) -> str:
    label = SECTION_LABELS[section_key]
    if not show_empty and not any([records, repairs, amounts, components, differences, missing]):
        return ""
    status_strip = render_status_strip(category) if category else ""
    summary = summary_for_section(label, records, repairs, amounts, components, differences, missing)
    findings_html = ""
    if section_findings:
        cards = "".join(
            render_finding_card(item, records_by_id, show_category=False)
            for item in section_findings
        )
        findings_html = subsection("Findings", f"<div class=\"finding-list\">{cards}</div>")

    # Evidence normally reaches the reader through the drill-down inside each
    # finding, so a standalone Evidence subsection would repeat those cards.
    # A section can still hold records while every finding that cites them
    # clusters under a different primary section; without this fallback that
    # section would show a status strip and summary with no substance behind
    # them. Rendering the grid only in that case keeps every record visible
    # without duplicating any card.
    orphan_evidence_html = ""
    if not section_findings and records:
        pointer = ""
        analyzed_in = (category or {}).get("analyzed_in") or []
        if analyzed_in:
            links = " \u00b7 ".join(
                f"<a href=\"#{escape(item['finding_id'])}\">{escape(item['title'])}</a>"
                f" <span class=\"cross-ref-where\">in {escape(item['section_label'])}</span>"
                for item in analyzed_in
            )
            pointer = (
                "<p class=\"cross-ref-note\">These records are analyzed under "
                f"{links}.</p>"
            )
        orphan_evidence_html = pointer + render_evidence_records(records)
    body = "".join([
        status_strip,
        summary,
        findings_html,
        subsection("Evidence", orphan_evidence_html),
        subsection("Related Repair Events", render_repairs(repairs)),
        subsection("Explicit Financial Amounts", render_amounts(amounts)),
        subsection("System Components", render_components(components)),
        subsection("Source Differences", render_differences(differences)),
        subsection("Missing Information", render_missing(missing)),
    ])
    return render_section(section_key, label, body)


def render_html(
    data: dict[str, Any],
    show_empty: bool = False,
    analysis: dict[str, Any] | None = None,
) -> str:
    # Anchor bookkeeping is per document, so a second call in the same process
    # does not inherit the first document's assigned anchors.
    _ANCHORED_EVIDENCE_IDS.clear()
    records = data.get("evidence_records", [])
    documents = data.get("documents", [])
    documents_by_id = {str(doc.get("document_id")): doc for doc in documents}
    records_by_id = {str(record.get("evidence_id")): record for record in records}

    if analysis is None:
        analysis = build_report_analysis(data)
    else:
        set_display_tables(analysis)
    analysis_generated = text(analysis.get("generated_at"))
    categories_by_key = {item["key"]: item for item in analysis["categories"]}
    findings_by_section: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for finding in analysis["findings"]:
        findings_by_section[finding["primary_section"]].append(finding)

    records_by_section = group_records(records)
    amounts_by_section = group_amounts(data.get("quoted_amounts", []), documents_by_id)
    repairs_by_section = group_by_related_evidence(data.get("repair_events", []), records_by_id, documents_by_id, ["related_evidence_ids"])
    components_by_section = group_by_related_evidence(data.get("system_components", []), records_by_id, documents_by_id, ["related_evidence_ids"], "category")
    differences_by_section = group_differences(data.get("source_differences", []), records_by_id)
    missing_by_section = group_missing(data.get("missing_information", []))

    category_sections: list[tuple[str, str, str, dict[str, Any] | None]] = []
    quality_items: list[dict[str, Any]] = []
    for section_key in SECTION_ORDER:
        section_records = records_by_section.get(section_key, [])
        section_repairs = repairs_by_section.get(section_key, [])
        section_amounts = amounts_by_section.get(section_key, [])
        section_components = components_by_section.get(section_key, [])
        section_differences = differences_by_section.get(section_key, [])
        section_missing = missing_by_section.get(section_key, [])
        category = categories_by_key.get(section_key)
        section_html = render_category_section(
            section_key,
            category,
            findings_by_section.get(section_key, []),
            records_by_id,
            section_records,
            section_repairs,
            section_amounts,
            section_components,
            section_differences,
            section_missing,
            show_empty,
        )
        if section_html:
            if category:
                quality_items.append(category)
            category_sections.append((section_key, SECTION_LABELS[section_key], section_html, category))

    title = text(data.get("property", {}).get("address")) or "Disclosure Analysis Report"
    metadata = data.get("extraction_metadata", {})
    counts = analysis["counts"]
    evidence_generated = text(metadata.get("generated_at"))
    stats = (
        f"{counts['documents']} documents analyzed | "
        f"{counts['evidence_records']} source-traceable evidence records | "
        f"{counts['findings']} analytical findings"
    )
    rendered_sections = [
        ("property-overview", "Property Metadata", render_section("property-overview", "Property Metadata", render_property(data.get("property", {}))), None),
        ("how-to-read", "How To Read This Report", render_section("how-to-read", "How To Read This Report", render_report_guide()), None),
        ("key-findings", "Key Findings", render_section("key-findings", "Key Findings", render_key_findings(analysis, records_by_id)), None),
        ("property-quality", "Property Quality Overview", render_section("property-quality", "Property Quality Overview", render_property_quality(quality_items, analysis["property_synthesis"])), None),
        ("open-questions", "Open Questions / Unresolved Information", render_section("open-questions", "Open Questions / Unresolved Information", render_open_questions(analysis)), None),
        ("cross-document-differences", "Cross-Document Differences", render_section("cross-document-differences", "Cross-Document Differences", render_cross_document_differences(analysis)), None),
        *category_sections,
        (
            "report-details",
            "Report Details",
            render_section(
                "report-details",
                "Report Details",
                render_report_details(evidence_generated, analysis_generated, counts, analysis.get("source_schema_version", "")),
            ),
            None,
        ),
    ]
    body = "".join(section_html for _, _, section_html, _ in rendered_sections)
    toc = render_toc(rendered_sections)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} - Disclosure Analysis Report</title>
<style>
:root {{
  color-scheme: light;
  --bg: #f6f5f1;
  --ink: #20262a;
  --muted: #667077;
  --line: #d9ddd6;
  --panel: #ffffff;
  --accent: #245b54;
  --accent-soft: #e5efec;
  --warn-soft: #fff4d8;
  --status-significant: #b4322a;
  --status-significant-line: #96261f;
  /* Notable is a lesser concern, so it reads as a pale clay step down from
     the significant red rather than as amber. Yellow is reserved for
     repair / cost evidence, which is a different axis from status. */
  --status-notable: #e3c9bd;
  --status-notable-line: #c19b8b;
  --status-notable-ink: #7a4a38;
  --status-unresolved: #ddd6ef;
  --status-unresolved-line: #b9ade0;
  --status-favorable: #d8efdd;
  --status-favorable-line: #93bf9c;
  --repair-soft: #fff5cc;
  --repair-line: #e4c55b;
  --repair-ink: #755d05;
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
h1 {{ margin: 0 0 8px; font-size: clamp(28px, 4vw, 42px); letter-spacing: 0; }}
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
  display: grid;
  grid-template-columns: minmax(0, 1fr) 22px;
  gap: 8px;
  align-items: center;
  padding: 7px 8px;
  border-radius: 6px;
  color: #344045;
  font-size: 13px;
  line-height: 1.25;
  text-decoration: none;
}}
.toc-label {{
  min-width: 0;
}}
.toc-badge-slot {{
  justify-self: end;
  display: block;
  width: 10px;
  height: 10px;
}}
.toc-dot {{
  justify-self: end;
  width: 10px;
  height: 10px;
  border-radius: 999px;
  border: 1px solid rgba(32, 38, 42, 0.18);
}}
.toc-dot-significant-concern {{ background: var(--status-significant); border-color: var(--status-significant-line); }}
.toc-dot-notable {{ background: var(--status-notable); border-color: var(--status-notable-line); }}
.toc-dot-unresolved {{ background: var(--status-unresolved); border-color: var(--status-unresolved-line); }}
.toc-dot-favorable {{ background: var(--status-favorable); border-color: var(--status-favorable-line); }}
.toc-dot-neutral {{ background: #ffffff; }}
.toc-dot-not-applicable {{ background: #d7dbd6; }}
.toc a:hover, .toc a:focus {{
  background: var(--accent-soft);
  color: var(--accent);
  outline: none;
}}
.toc a:hover .toc-badge-low, .toc a:focus .toc-badge-low {{
  background: #f2c8c3;
  color: #8b2924;
}}
.toc a:hover .toc-badge-medium, .toc a:focus .toc-badge-medium {{
  background: #d85a50;
}}
.toc a:hover .toc-badge-high, .toc a:focus .toc-badge-high {{
  background: #a82822;
}}
.toc a:hover .toc-badge-critical, .toc a:focus .toc-badge-critical {{
  background: #741713;
}}
section {{
  margin: 0 0 30px;
  /* Clear the sticky heading band when jumping to an anchor. */
  scroll-margin-top: 8px;
}}
/* Sticky category heading. Each h2 sticks only within its own section, so
   scrolling into the next category pushes the previous heading out and the new
   one takes its place — no JS, no fixed overlay. The negative top margin plus
   matching padding keeps the sticky band flush with the page background so
   content never shows through behind the text. */
section > h2 {{
  position: sticky;
  top: 0;
  /* Above in-content stacking, including the quality node hover lift (30). */
  z-index: 40;
  margin: -6px 0 12px;
  padding: 10px 0 8px;
  background: var(--bg);
}}
section:target > h2 {{ color: var(--accent); }}
/* Targets inside a section must clear the sticky heading band too, or jumping
   to a finding or an evidence card lands it underneath the heading. */
.finding-card, .evidence-card {{ scroll-margin-top: 60px; }}
h2 {{ margin: 0 0 12px; font-size: 22px; }}
h3 {{ margin: 0 0 8px; font-size: 15px; }}
h4 {{ margin: 12px 0 8px; font-size: 14px; color: var(--accent); }}
/* Subsection = a region label ("Evidence", "Findings"), not a content title.
   It uses a different visual language from the titles inside it, so the two
   never compete on size: a small tracked uppercase label above indented
   content reads as a parent regardless of what the child headings do. */
.subsection-label {{
  margin: 0 0 10px;
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
  color: var(--muted);
}}
.subsection-body {{
  padding-left: 14px;
  border-left: 1px solid var(--line);
}}
.status-strip {{
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 0 0 12px;
}}
.status-strip-item {{
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 132px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
}}
.status-strip-label {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.02em;
  text-transform: uppercase;
}}
.status-strip-value {{
  color: var(--ink);
  font-size: 17px;
  font-weight: 700;
  line-height: 1.1;
}}
.status-strip-signal {{ font-size: 14px; }}
.status-strip-item small {{
  color: var(--muted);
  font-size: 11px;
  line-height: 1.25;
}}
.status-badge {{
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  padding: 3px 9px;
  border: 1px solid transparent;
  border-radius: 999px;
  font-size: 12px;
  font-weight: 700;
  line-height: 1.3;
}}
.status-significant-concern {{
  background: var(--status-significant);
  border-color: var(--status-significant-line);
  color: #fff;
}}
.status-notable {{
  background: var(--status-notable);
  border-color: var(--status-notable-line);
  color: var(--status-notable-ink);
}}
.status-unresolved {{
  background: var(--status-unresolved);
  border-color: var(--status-unresolved-line);
  color: #3c3a63;
}}
.status-favorable {{
  background: var(--status-favorable);
  border-color: var(--status-favorable-line);
  color: #1f5037;
}}
.status-neutral {{
  background: #f4f5f2;
  border-color: var(--line);
  color: #4a5358;
}}
.status-not-applicable {{
  background: #eceee9;
  border-color: #d7dbd6;
  color: #5c6560;
}}
.strength-badge {{
  display: inline-flex;
  align-items: center;
  align-self: flex-start;
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: var(--panel);
  color: #46525a;
  font-size: 12px;
  font-weight: 650;
}}
.strength-strong {{ background: #eef3f8; border-color: #c8d8e8; color: #26476a; }}
.strength-moderate {{ background: #f2f4f1; border-color: #d5dbd3; color: #495449; }}
.strength-limited {{ background: #f7f4ee; border-color: #e0d7c6; color: #6b5c3d; }}
/* Mixed = concern and favorable together. Kept off purple (that is Unresolved)
   and off yellow (that is repair / cost) so it collides with neither axis. */
.strength-mixed {{ background: #eaf0f0; border-color: #c6d5d4; color: #35544f; }}
/* Repair / cost evidence owns yellow. This is a different axis from
   analytical status, so it must not reuse a status colour. */
.signal-chip {{
  display: inline-flex;
  align-items: baseline;
  gap: 6px;
  padding: 3px 9px;
  border: 1px solid var(--repair-line);
  border-radius: 999px;
  background: var(--repair-soft);
  font-size: 12px;
}}
.signal-chip-label {{
  color: var(--repair-ink);
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
}}
.signal-chip-value {{ color: var(--repair-ink); font-weight: 700; }}
.finding-list {{
  display: grid;
  gap: 12px;
}}
/* Findings are uniform surfaces. Status is stated in words by the badge in
   every card, so tinting the card too encoded the same thing twice and made a
   list of findings read as a heat map. One neutral raised surface, no border;
   colour here now means only "you are pointing at this". White also keeps the
   evidence cards inside reading as a recessed layer. */
.finding-card {{
  padding: 14px 16px;
  border: none;
  border-radius: 10px;
  background: var(--panel);
  transition: background-color 120ms ease, box-shadow 120ms ease;
}}
.finding-card:hover {{
  background: #fbfaf7;
  box-shadow: 0 2px 6px rgba(32, 38, 42, 0.10);
}}
.finding-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
}}
.finding-head h3 {{ margin: 0; font-size: 16px; line-height: 1.3; }}
.finding-id {{
  flex: 0 0 auto;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
}}
.finding-meta {{
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 9px 0 0;
}}
.finding-categories {{
  margin: 8px 0 0;
  font-size: 12px;
}}
.finding-categories a {{ color: var(--accent); text-decoration: none; }}
.finding-categories a:hover {{ text-decoration: underline; }}
.finding-summary {{
  margin: 9px 0 0;
  font-size: 14px;
  line-height: 1.55;
}}
.finding-evidence {{ margin-top: 16px; }}
/* No border here. The finding card already draws one, and a second hairline
   inside it read as two competing outlines. Mark the region the same way a
   subsection does — a small tracked label over indented content — and let the
   evidence cards' deeper surface do the grouping. */
.finding-evidence > summary {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0;
  border: none;
  background: none;
  cursor: pointer;
  list-style: none;
}}
.finding-evidence > summary::-webkit-details-marker {{ display: none; }}
.finding-evidence > summary:hover .finding-evidence-toggle,
.finding-evidence > summary:focus .finding-evidence-toggle {{
  text-decoration: underline;
}}
.finding-evidence > summary:focus {{ outline: none; }}
.finding-evidence > .grid {{
  margin-top: 10px;
  padding-left: 12px;
}}
/* "Evidence" is the region label and carries the tracked-uppercase treatment;
   the source/count detail beside it stays sentence case so document names and
   record counts remain readable. */
.finding-evidence-summary {{
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}}
.finding-evidence-label {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}}
.finding-evidence-meta {{
  color: var(--muted);
  font-size: 12px;
}}
.finding-evidence-toggle {{
  color: var(--accent);
  font-size: 12px;
  font-weight: 700;
}}
.section-intro {{
  margin: 0 0 12px;
  color: #46525a;
  font-size: 13px;
  line-height: 1.5;
}}
.open-question-list, .difference-list {{ display: grid; gap: 10px; }}
.open-question, .difference-block {{
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
}}
.open-question {{ background: #f8f6fc; border-color: #ddd4ee; }}
.open-question-head, .difference-block h3 {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}}
.open-question-head h3, .difference-block h3 {{ margin: 0; font-size: 15px; }}
.open-question-kind {{
  flex: 0 0 auto;
  color: #574a76;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}}
.open-question-text, .difference-summary {{
  margin: 8px 0 0;
  font-size: 14px;
  line-height: 1.55;
}}
.open-question-basis {{
  margin: 6px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.45;
}}
.open-question-foot {{ margin-top: 9px; }}
.open-question-section, .difference-sections a {{
  color: var(--accent);
  font-size: 12px;
  font-weight: 650;
  text-decoration: none;
}}
.open-question-section:hover, .difference-sections a:hover {{ text-decoration: underline; }}
.difference-sections {{ margin: 9px 0 0; }}
.amount-cards {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 9px;
  margin: 0 0 10px;
}}
.amount-card {{
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: var(--panel);
}}
.amount-card b {{ font-size: 19px; line-height: 1.15; }}
.amount-card-kind {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}}
.amount-card small {{ color: #46525a; font-size: 12px; line-height: 1.4; }}
.amount-kind-repair-quote {{ background: #fdf6f5; border-color: #e3bdb8; }}
.amount-kind-historical-cost {{ background: #f7f7f4; }}
.amount-kind-valuation {{ background: #f3f7f4; border-color: #ccdfd4; }}
.amount-kind-financing {{ background: #f4f0f8; border-color: #ddd0ea; }}
.amount-kind-tax {{ background: #f2f5f8; border-color: #cfdce8; }}
.amount-kind-hoa {{ background: #f4f7f2; border-color: #d5e2cd; }}
.report-details {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 8px;
}}
.report-detail {{
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
}}
.report-detail span {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}}
.report-detail b {{ font-size: 13px; font-weight: 650; word-break: break-word; }}
.quality-overview {{
  margin: 0;
}}
.quality-map {{
  display: grid;
  grid-template-columns: minmax(150px, 200px) minmax(0, 1fr) minmax(150px, 200px);
  gap: 14px;
  align-items: start;
  padding: 16px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: linear-gradient(180deg, #f3f6f2 0%, #eef1ec 100%);
}}
.quality-rail {{
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.88);
  box-shadow: 0 1px 0 rgba(32, 38, 42, 0.04);
}}
.quality-rail > p {{
  margin: 0 0 2px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}}
.quality-rail-empty {{
  border: 1px dashed var(--line);
  background: transparent;
  box-shadow: none;
}}
.house-map {{
  position: relative;
  min-height: 340px;
  padding: 96px 0 0;
}}
.house-roof-shape {{
  position: absolute;
  top: 0;
  left: 2%;
  width: 96%;
  height: 128px;
  background: linear-gradient(180deg, #e2e7de 0%, #d5dcd2 100%);
  border: 1px solid #c3ccbe;
  border-bottom: 0;
  clip-path: polygon(50% 0, 100% 100%, 0 100%);
}}
.house-roof-nodes {{
  position: relative;
  z-index: 2;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
  width: 62%;
  margin: 0 auto 10px;
}}
.house-body {{
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  min-height: 200px;
  padding: 12px;
  border: 1px solid #c3ccbe;
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.92);
}}
.quality-node {{
  position: relative;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 5px;
  min-height: 68px;
  padding: 8px 9px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
  color: var(--ink);
  text-decoration: none;
}}
.quality-node:hover, .quality-node:focus {{
  z-index: 30;
  border-color: var(--accent);
  box-shadow: 0 2px 8px rgba(32, 38, 42, 0.12);
  outline: none;
}}
.quality-node-title {{
  font-size: 12px;
  font-weight: 750;
  line-height: 1.2;
}}
.quality-node-stats {{
  display: grid;
  gap: 2px;
}}
.quality-node-stats small {{
  color: var(--muted);
  font-size: 11px;
  line-height: 1.15;
}}
.quality-node-status {{
  font-size: 11px;
  font-weight: 700;
  line-height: 1.2;
}}
.quality-status-significant-concern {{
  background: var(--status-significant);
  border-color: var(--status-significant-line);
  color: #fff;
}}
.quality-status-significant-concern .quality-node-stats small {{ color: rgba(255, 255, 255, 0.88); }}
.quality-status-notable {{
  background: var(--status-notable);
  border-color: var(--status-notable-line);
  color: var(--status-notable-ink);
}}
.quality-status-notable .quality-node-stats small {{ color: #8a5744; }}
.quality-status-unresolved {{
  background: var(--status-unresolved);
  border-color: var(--status-unresolved-line);
  color: #3c3a63;
}}
.quality-status-unresolved .quality-node-stats small {{ color: #514d7a; }}
.quality-status-favorable {{
  background: var(--status-favorable);
  border-color: var(--status-favorable-line);
  color: #1f5037;
}}
.quality-status-favorable .quality-node-stats small {{ color: #416a51; }}
.quality-status-neutral {{
  background: var(--panel);
  border-color: var(--line);
  color: var(--ink);
}}
.quality-status-not-applicable {{
  background: #eceee9;
  border-color: #d7dbd6;
  color: #5c6560;
}}
.quality-status-not-applicable .quality-node-stats small {{ color: #6f7872; }}
.quality-node-amount {{ font-weight: 650; }}
.quality-synthesis {{
  margin: 0 0 14px;
  font-size: 14px;
  line-height: 1.55;
}}
.quality-legend {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  margin-top: 14px;
  padding-top: 12px;
}}
.legend-item {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: #46525a;
  font-size: 12px;
}}
.legend-swatch {{
  width: 12px;
  height: 12px;
  border-radius: 3px;
  border: 1px solid rgba(32, 38, 42, 0.16);
}}
.legend-significant-concern {{ background: var(--status-significant); border-color: var(--status-significant-line); }}
.legend-notable {{ background: var(--status-notable); border-color: var(--status-notable-line); }}
.legend-unresolved {{ background: var(--status-unresolved); border-color: var(--status-unresolved-line); }}
.legend-favorable {{ background: var(--status-favorable); border-color: var(--status-favorable-line); }}
.legend-neutral {{ background: #ffffff; }}
.legend-not-applicable {{ background: #eceee9; border-color: #d7dbd6; }}
.legend-note {{
  color: var(--muted);
  font-size: 11px;
  font-style: italic;
}}
.summary {{
  margin: 0 0 14px;
  padding: 12px 14px;
  background: var(--warn-soft);
  border: 1px solid #e8d59a;
  border-radius: 8px;
}}
.summary p {{ margin: 0 0 8px; }}
.summary p:last-child {{ margin-bottom: 0; }}
/* Refs flow inline after the sentence. They were absolutely positioned in a
   fixed-width gutter, which capped them at two rows and silently clipped the
   rest — a citation list must show every record it cites. */
.summary-refs {{
  display: inline-flex;
  flex-wrap: wrap;
  gap: 3px;
  margin-left: 6px;
  vertical-align: super;
  line-height: 1;
  font-size: 10px;
  font-style: normal;
}}
.summary-ref {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 2px 4px;
  border: 1px solid #d8d3c7;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  color: var(--muted);
  font-weight: 750;
  text-decoration: none;
  /* An ID must not be split across a line break when the cluster flows inline. */
  white-space: nowrap;
}}
.summary-ref:hover, .summary-ref:focus {{
  color: var(--accent);
  border-color: #b8c9c4;
  outline: none;
}}
.guide-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}}
.guide-card {{
  background: var(--panel);
  border: 1px solid var(--line);
  border-radius: 8px;
  padding: 12px;
}}
.guide-card p {{ margin: 0 0 8px; color: #323b3f; }}
.guide-card p:last-child {{ margin-bottom: 0; }}
.guide-note {{ color: var(--muted); font-size: 13px; }}
.swatch {{
  display: inline-block;
  width: 12px;
  height: 12px;
  margin-right: 6px;
  border-radius: 3px;
  border: 1px solid var(--line);
  vertical-align: -1px;
}}
.swatch-significant {{ background: var(--status-significant); border-color: var(--status-significant-line); }}
.swatch-notable {{ background: var(--status-notable); border-color: var(--status-notable-line); }}
.swatch-repair {{ background: var(--repair-soft); border-color: var(--repair-line); }}
.swatch-unresolved {{ background: var(--status-unresolved); border-color: var(--status-unresolved-line); }}
.swatch-favorable {{ background: var(--status-favorable); border-color: var(--status-favorable-line); }}
.swatch-neutral {{ background: #ffffff; border-color: var(--line); }}
.swatch-na {{ background: #eceee9; border-color: #d7dbd6; }}
.overview {{
  display: grid;
  gap: 10px;
  margin: 0;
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
/* Evidence cards sit inside a finding card that already carries its own
   status tint and border. Repeating a border there produced two nested
   outlines per card, and the favorable/neutral tints were literally the same
   value as their parent, so the cards vanished into it. Drop the border and
   step each tone one shade deeper than the finding it sits in: the nesting
   now reads by surface depth alone. */
.evidence-card {{
  border: none;
  box-shadow: none;
  background: #f1efe9;
}}
.evidence-card.evidence-concern {{
  background: #f9e9e6;
}}
/* A lesser observation — an age statement, a source "further inspection"
   priority. Visibly softer than a concern so it does not read as a defect. */
.evidence-card.evidence-attention {{
  background: #f5ece4;
}}
.evidence-card.evidence-favorable {{
  background: #e7f1e8;
}}
.evidence-card.evidence-neutral {{
  background: #f1efe9;
}}
.evidence-card h3 {{
  margin: 0 0 8px;
  font-size: 16px;
  line-height: 1.35;
}}
dt {{ color: var(--muted); font-size: 12px; text-transform: uppercase; }}
dd {{ margin: 3px 0 0; font-weight: 650; }}
.subsection {{ margin: 0 0 22px; }}
.amount-group {{ margin: 0 0 14px; }}
/* A parallel block heading inside Explicit Financial Amounts. Kept at full
   weight: Totals and Itemized are peers, not children of each other. */
.amount-group-title {{
  margin: 0 0 8px;
  font-size: 14px;
  color: var(--accent);
}}
.amount-note {{ margin: 0 0 8px; color: var(--muted); font-size: 13px; }}
.grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
  gap: 10px;
}}
.evidence-cluster {{
  margin: 0 0 30px;
  padding-top: 0;
}}
.evidence-cluster:last-child {{
  margin-bottom: 0;
}}
.evidence-cluster-heading {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin: 0 0 12px;
}}
.evidence-cluster-title {{
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 8px;
}}
.evidence-cluster-title h4 {{
  margin: 0;
  color: var(--accent);
  font-size: 14px;
  line-height: 1.3;
}}
.record-count {{
  flex: 0 0 auto;
  color: var(--muted);
  font-size: 12px;
}}
.group-badge, .record-tone, .record-repair-label {{
  display: inline-flex;
  align-items: center;
  min-height: 20px;
  padding: 2px 7px;
  border-radius: 999px;
  border: 1px solid transparent;
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}}
.group-badge-issue, .record-tone-issue {{
  background: #f7e9e6;
  border-color: #e3c1bc;
  color: #8a4941;
}}
.group-badge-attention, .record-tone-attention {{
  background: #f2e8e0;
  border-color: #ddcabb;
  color: #7d5e46;
}}
.group-badge-favorable, .record-tone-favorable {{
  background: #e9f3e9;
  border-color: #c9deca;
  color: #536f4f;
}}
.group-badge-context, .record-tone-context {{
  background: #ecefed;
  border-color: #d8ddda;
  color: #536166;
}}
.group-badge-mixed {{
  background: #e8eeee;
  border-color: #c6d5d4;
  color: #35544f;
}}
.record-repair-label {{
  background: var(--repair-soft);
  border-color: var(--repair-line);
  color: var(--repair-ink);
}}
.evidence-ungrouped {{
  margin-top: 10px;
}}
/* Points from a category that holds records but no finding of its own to the
   finding elsewhere that actually analyzes them. */
.cross-ref-note {{
  margin: 0 0 10px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.5;
}}
.cross-ref-note a {{ color: var(--accent); font-weight: 650; }}
.cross-ref-where {{ color: var(--muted); font-size: 12px; }}
.record-top {{
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 8px;
}}
.record-labels {{
  display: inline-flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  order: 1;
}}
.record-id {{ color: var(--muted); font-size: 12px; order: 2; margin-left: auto; white-space: nowrap; }}
.meta {{ display: flex; flex-wrap: wrap; gap: 5px; margin: 0; }}
.meta span, .source {{
  display: inline-flex;
  align-items: center;
  min-height: 22px;
  padding: 2px 6px;
  border-radius: 999px;
  font-size: 11px;
}}
.meta .tag {{
  border: 1px solid transparent;
  background: var(--accent-soft);
  color: var(--accent);
}}
.meta .tag-type {{ background: #e8f0fb; color: #244f78; border-color: #c7dbf1; }}
.meta .tag-reported-by {{ background: #f0eafa; color: #5d467c; border-color: #ddcdec; }}
.meta .tag-category {{ background: #e5f2ef; color: #295f57; border-color: #c8dfda; }}
.meta .tag-response {{ background: #fde7db; color: #884022; border-color: #efb79a; }}
.meta .tag-certainty {{ background: #e9eef8; color: #3d5274; border-color: #d1daec; }}
.meta .tag-confidence {{ background: #edf4e7; color: #4e673b; border-color: #d6e4c9; }}
.meta .tag-item {{ background: #f6eee4; color: #6f5332; border-color: #e4d3bf; }}
.meta .tag-inspection {{ background: #faeadf; color: #7b4d2d; border-color: #e9cebc; }}
.meta .tag-location {{ background: #e6f2f7; color: #285d70; border-color: #c9e0e9; }}
.meta .tag-component {{ background: #ebf3e4; color: #526837; border-color: #d4e2c6; }}
.meta .tag-source-class {{ background: #f8e8ec; color: #804858; border-color: #ebcdd6; }}
.source {{
  background: #ecefed;
  color: #536166;
}}
.raw {{
  margin: 0;
  color: #3c474b;
  font-size: 14px;
  line-height: 1.5;
}}
.raw span {{
  display: inline;
  margin: 0 4px 0 0;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}}
.evidence-details {{
  margin-top: 12px;
  padding-top: 0;
}}
.detail-line {{
  margin: 0 0 5px;
  color: #3c474b;
  font-size: 13px;
  line-height: 1.45;
}}
.detail-line:last-child {{ margin-bottom: 0; }}
.notes, .empty {{
  color: var(--muted);
  font-size: 13px;
}}
.evidence-footer {{
  margin-top: 14px;
  padding-top: 0;
}}
.sources {{ display: flex; flex-wrap: wrap; gap: 5px; margin-top: 7px; }}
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
@media (max-width: 920px) {{
  .quality-map {{
    grid-template-columns: 1fr;
  }}
  .quality-rail {{
    flex-flow: row wrap;
    align-items: stretch;
  }}
  .quality-rail p {{
    flex: 0 0 100%;
  }}
  .quality-rail-empty {{
    display: none;
  }}
  .quality-rail .quality-node {{
    flex: 1 1 160px;
  }}
}}
@media (max-width: 720px) {{
  main.report-shell {{
    display: block;
    padding: 16px;
  }}
  /* Narrow screens need the horizontal space more than the hierarchy cue. */
  .subsection-body {{
    padding-left: 8px;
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
  .status-strip-item {{
    min-width: 0;
    flex: 1 1 140px;
  }}
  .house-map {{
    min-height: 0;
    padding: 44px 0 0;
  }}
  .house-roof-shape {{
    left: 4%;
    width: 92%;
    height: 92px;
  }}
  .house-roof-nodes, .house-body {{
    grid-template-columns: 1fr;
  }}
  .house-body {{
    min-height: 0;
  }}
  table {{ display: block; overflow-x: auto; }}
}}
</style>
</head>
<body>
<header>
  <h1>Disclosure Analysis Report</h1>
  <p class="subtitle">{escape(title)}</p>
  <p class="subtitle subtitle-stats">{escape(stats)}</p>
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


def build_report_analysis(data: dict[str, Any]) -> dict[str, Any]:
    """Derive the Layer 2 analysis and register its presentation strings."""
    analysis = build_analysis(
        data, generated_at=datetime.now().astimezone().isoformat(timespec="seconds")
    )
    set_display_tables(analysis)
    return analysis


def analysis_document(data: dict[str, Any], analysis: dict[str, Any]) -> dict[str, Any]:
    """The serializable `property_analysis.json` payload.

    Carries a `source` fingerprint so Layer 3 can refuse to pair this file
    with a re-extracted `property_evidence.json` whose evidence IDs have
    shifted — a mismatch that would otherwise fail silently.
    """
    metadata = data.get("extraction_metadata", {}) or {}
    return {
        "schema_version": analysis.get("schema_version"),
        "generated_at": analysis.get("generated_at"),
        "source": {
            "schema_version": text(data.get("schema_version")),
            "extraction_generated_at": text(metadata.get("generated_at")),
            "evidence_record_count": len(data.get("evidence_records", []) or []),
            "document_count": len(data.get("documents", []) or []),
        },
        "counts": analysis.get("counts", {}),
        "findings": analysis.get("findings", []),
        "key_finding_ids": analysis.get("key_finding_ids", []),
        "categories": analysis.get("categories", []),
        # Presentation tables: everything a consumer needs to render this
        # package without re-deriving a semantic judgement.
        "evidence_display": analysis.get("evidence_display", {}),
        "amount_display": analysis.get("amount_display", {}),
        "section_index": analysis.get("section_index", {}),
        "open_questions": analysis.get("open_questions", []),
        "cross_document_differences": analysis.get("cross_document_differences", []),
        "property_synthesis": analysis.get("property_synthesis", ""),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_path", type=Path, help="Path to property_evidence.json")
    parser.add_argument("html_path", type=Path, nargs="?", help="Output HTML path")
    parser.add_argument("--show-empty", action="store_true", help="Render empty category sections")
    parser.add_argument(
        "--emit-analysis",
        type=Path,
        nargs="?",
        const=Path("property_analysis.json"),
        metavar="PATH",
        help=(
            "Also write the derived Layer 2 analysis (findings, key_finding_ids, "
            "categories, evidence_display) as JSON. Defaults to "
            "property_analysis.json beside the input."
        ),
    )
    args = parser.parse_args()

    data = load_json(args.json_path)
    output = args.html_path or args.json_path.with_name("property_analysis_report.html")

    # One derivation feeds both artifacts, so the JSON and the HTML can never
    # disagree about the same package.
    analysis = build_report_analysis(data)
    output.write_text(
        render_html(data, show_empty=args.show_empty, analysis=analysis), encoding="utf-8"
    )
    print(f"Wrote {output}")

    if args.emit_analysis is not None:
        analysis_path = args.emit_analysis
        if not analysis_path.is_absolute() and analysis_path.parent == Path("."):
            analysis_path = args.json_path.with_name(analysis_path.name)
        analysis_path.write_text(
            json.dumps(analysis_document(data, analysis), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Wrote {analysis_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
