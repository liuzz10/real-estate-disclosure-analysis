#!/usr/bin/env python3
"""Render the Layer 3 guidance HTML from property_metrics.json.

Usage:
    python3 render_guidance_report.py <property_metrics.json> [output.html]

This renderer derives nothing about the property. Scores, bands, band labels,
examination states, applicability reasons, and every deduction label are read
from the artifact; the only thing computed here is the mapping from a band slug
to a CSS class. If a value is needed and is not in the artifact, add it in
`guidance_model.py` and re-extract rather than deriving it here -- a second copy
of a rule in the renderer would eventually disagree with the JSON a reader can
audit.

Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from html import escape
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------
# Fixed report copy. This describes the report itself, not the property, so it
# belongs to the renderer rather than the artifact.
# --------------------------------------------------------------------------

GUIDE_CARDS: list[tuple[str, list[str]]] = [
    (
        "Two Separate Scores",
        [
            "<b>Recorded Condition</b> counts what the documents record about the state of a section.",
            "<b>Disclosure Completeness</b> measures how well documented that section is.",
            "They are never combined. A section nobody inspected scores well on condition simply "
            "because no problem was written down, so a single blended number would hide exactly the "
            "gap a buyer needs to see.",
        ],
    ),
    (
        "Reading A Low Score",
        [
            "A low <b>condition</b> score means the documents record adverse items, not that the "
            "property was rated by an engineer.",
            "A low <b>disclosure</b> score means the package leaves questions open, which is a fact "
            "about the paperwork rather than about the building.",
            "Every point deducted is listed with its reason, so any score can be traced to the "
            "records behind it.",
        ],
    ),
    (
        "What Is Not Scored",
        [
            "A section whose subject does not exist is not scored. A property with no HOA is never "
            "penalised for having no HOA documents.",
            "Sections describing paperwork rather than the dwelling — title, hazards, identity — "
            "carry no condition score, because a title report cannot be in poor repair.",
            "This report contains no cost estimates, no view on which conflicting source is correct, "
            "and no legal or negotiation advice.",
        ],
    ),
]

EXAMINATION_NOTE = (
    "Examination coverage states how far a professional actually looked. A section can accumulate "
    "professional records that all decline to examine it: “someone wrote about this” is not "
    "“someone examined this”."
)


def text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def slug(value: str) -> str:
    return text(value).replace("_", "-")


def render_score_block(axis_key: str, axis: dict[str, Any] | None, reason: str = "") -> str:
    """One axis of one section. An unscored axis states why, never a zero."""
    if not axis:
        note = escape(reason) if reason else "Not scored for this section."
        return (
            f"<div class=\"axis axis-{escape(axis_key)} axis-unscored\">"
            f"<span class=\"axis-score\">&mdash;</span>"
            f"<span class=\"axis-band\">{note}</span>"
            "</div>"
        )
    cap_reason = text(axis.get("band_cap_reason"))
    cap_note = (
        f"<span class=\"axis-cap\" title=\"{escape(cap_reason)}\">"
        f"held at this band</span>"
        if cap_reason
        else ""
    )
    return (
        f"<div class=\"axis axis-{escape(axis_key)} band-{escape(slug(axis['band']))}\">"
        f"<span class=\"axis-score\">{int(axis['score'])}</span>"
        f"<span class=\"axis-band\">{escape(text(axis['band_label']))}</span>"
        f"{cap_note}"
        "</div>"
    )


def render_deductions(axis: dict[str, Any] | None) -> str:
    if not axis or not axis.get("deductions"):
        return "<p class=\"no-deductions\">No points deducted.</p>"
    capped_badge = (
        "<span class=\"ded-capped\" title=\"Further occurrences do not deduct more\">capped</span>"
    )
    rows = "".join(
        "<tr>"
        f"<td class=\"ded-points\">&minus;{int(item['points'])}</td>"
        f"<td>{escape(text(item['label']))}</td>"
        f"<td class=\"ded-count\">{int(item['count'])}"
        f"{capped_badge if item.get('capped') else ''}"
        "</td>"
        "</tr>"
        for item in axis["deductions"]
    )
    return (
        "<table class=\"deductions\">"
        "<thead><tr><th>Points</th><th>Reason</th><th>Count</th></tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
    )


def render_section_card(row: dict[str, Any], axis_index: dict[str, Any]) -> str:
    applicability = text(row.get("applicability"))
    label = escape(text(row.get("label")))

    if applicability != "applies":
        return (
            f"<article class=\"section-card unscored\" id=\"section-{escape(slug(row['section']))}\">"
            "<div class=\"section-head\">"
            f"<h3>{label}</h3>"
            f"<span class=\"applicability applicability-{escape(slug(applicability))}\">"
            f"{escape('Not applicable' if applicability == 'not_applicable' else 'Undetermined')}"
            "</span>"
            "</div>"
            f"<p class=\"applicability-reason\">{escape(text(row.get('applicability_reason')))}</p>"
            "</article>"
        )

    disclosure = row.get("disclosure") or {}
    examination = text(disclosure.get("examination"))

    counts = [
        f"{int(row.get('evidence_records', 0))} evidence",
        f"{int(row.get('professional_records', 0))} professional",
        f"{int(row.get('finding_count', 0))} findings",
    ]
    limitation_count = int(row.get("inspection_limitation_records", 0))
    if limitation_count:
        counts.append(f"{limitation_count} stated limits")

    layer2 = ""
    if text(row.get("layer2_phrase")):
        layer2 = (
            "<p class=\"layer2\">"
            f"<span class=\"layer2-label\">Layer 2 reads this section as</span> "
            f"{escape(text(row.get('layer2_phrase')))}"
            "</p>"
        )

    counts_text = " \u00b7 ".join(counts)
    condition_block = render_score_block(
        "condition", row.get("condition"), text(row.get("condition_omitted_reason"))
    )
    disclosure_block = render_score_block("disclosure", disclosure)
    condition_label = escape(text(axis_index["condition"]["label"]))
    disclosure_label = escape(text(axis_index["disclosure"]["label"]))

    return (
        f"<article class=\"section-card\" id=\"section-{escape(slug(row['section']))}\">"
        "<div class=\"section-head\">"
        f"<h3>{label}</h3>"
        f"<span class=\"examination examination-{escape(slug(examination))}\">"
        f"{escape(text(disclosure.get('examination_label')))}</span>"
        "</div>"
        "<div class=\"axes\">"
        "<div class=\"axis-cell\">"
        f"<span class=\"axis-name\">{condition_label}</span>"
        f"{condition_block}"
        "</div>"
        "<div class=\"axis-cell\">"
        f"<span class=\"axis-name\">{disclosure_label}</span>"
        f"{disclosure_block}"
        "</div>"
        "</div>"
        f"<p class=\"counts\">{escape(counts_text)}</p>"
        f"{render_coverage(row.get('coverage'))}"
        f"{layer2}"
        "<details class=\"trail\">"
        "<summary><span class=\"trail-label\">Deductions</span>"
        "<span class=\"trail-toggle\">Show how each score was reached</span></summary>"
        "<div class=\"trail-body\">"
        f"<h4>{condition_label}</h4>"
        f"{render_deductions(row.get('condition'))}"
        f"<h4>{disclosure_label}</h4>"
        f"{render_deductions(disclosure)}"
        "</div>"
        "</details>"
        "</article>"
    )


def render_key_factors(metrics: dict[str, Any]) -> str:
    """Continuous quantities reported outside the two scored axes.

    Years are shown as years. The artifact states them and this renderer only
    formats them; no figure here is converted to a score.
    """
    factors = metrics.get("key_factors") or {}
    roof = factors.get("roof_remaining_life") or {}
    weighted = roof.get("weighted_average_years")
    shortest = roof.get("shortest_component_years")

    if weighted is None:
        return (
            "<div class=\"factor-card factor-unavailable\">"
            "<span class=\"factor-name\">Roof Remaining Life</span>"
            "<span class=\"factor-value\">&mdash;</span>"
            f"<p class=\"factor-basis\">{escape(text(roof.get('basis')))}</p>"
            "</div>"
        )

    rows = "".join(
        "<tr>"
        f"<td>{escape(text(item.get('name')))}</td>"
        f"<td class=\"factor-years\">{int(item['remaining_years'])}</td>"
        f"<td class=\"factor-years\">{int(item['useful_life_years'])}</td>"
        "</tr>"
        for item in roof.get("components", [])
    )

    partial_note = ""
    if roof.get("partial"):
        partial_note = (
            "<p class=\"factor-note\">Some components carry no cost figure, so the average "
            "covers only those that do.</p>"
        )

    return (
        "<div class=\"factor-grid\">"
        "<div class=\"factor-card\">"
        "<span class=\"factor-name\">Roof Remaining Life</span>"
        f"<span class=\"factor-value\">{weighted}<small>years</small></span>"
        "<span class=\"factor-qualifier\">Weighted across roof components</span>"
        "</div>"
        "<div class=\"factor-card\">"
        "<span class=\"factor-name\">Soonest Component Due</span>"
        f"<span class=\"factor-value\">{int(shortest)}<small>years</small></span>"
        "<span class=\"factor-qualifier\">The part of the roof due first</span>"
        "</div>"
        "</div>"
        "<p class=\"factor-explain\">These two answer different questions. The weighted figure "
        "says how much life the assembly has left overall; the soonest figure says how soon the "
        "first part of it comes due. Two properties can share an average of thirteen years while "
        "one has a component due in three.</p>"
        "<table class=\"factor-table\">"
        "<thead><tr><th>Component</th><th>Years left</th><th>Useful life</th></tr></thead>"
        f"<tbody>{rows}</tbody>"
        "</table>"
        f"<p class=\"factor-basis\">{escape(text(roof.get('basis')))} "
        f"{escape(text(roof.get('weighting_note')))}</p>"
        f"{partial_note}"
        f"<p class=\"factor-note\">{escape(text(factors.get('availability_note')))}</p>"
    )


def render_coverage(coverage: dict[str, Any] | None) -> str:
    """Expected components against those a professional examined."""
    if not coverage:
        return ""
    covered = int(coverage["covered_count"])
    expected = int(coverage["expected_count"])
    ratio = float(coverage["ratio"])
    band = "full" if ratio >= 1 else "most" if ratio >= 0.8 else "half" if ratio >= 0.5 else "few" if ratio > 0 else "none"

    missing = coverage.get("not_covered") or []
    missing_html = ""
    if missing:
        items = ", ".join(escape(item.replace("_", " ")) for item in missing)
        missing_html = f"<p class=\"coverage-missing\"><b>Not examined:</b> {items}</p>"

    source = text(coverage.get("expected_source_label"))
    source_html = (
        f"<p class=\"coverage-source\"><b>Expected from:</b> {escape(source)}</p>"
        if source
        else ""
    )

    return (
        f"<div class=\"coverage coverage-{escape(band)}\">"
        "<div class=\"coverage-head\">"
        "<span class=\"coverage-label\">Components examined</span>"
        f"<span class=\"coverage-count\">{covered} of {expected}</span>"
        "</div>"
        f"<div class=\"coverage-bar\"><span style=\"width:{round(ratio * 100)}%\"></span></div>"
        f"{missing_html}"
        f"{source_html}"
        "</div>"
    )


def render_summary(metrics: dict[str, Any]) -> str:
    summary = metrics["property_summary"]
    axis_index = metrics["axis_index"]
    cards = []
    for axis_key in ("condition", "disclosure"):
        score = summary.get(f"{axis_key}_score")
        band = text(summary.get(f"{axis_key}_band"))
        scored = int(summary.get(f"sections_scored_{axis_key}", 0))
        value = "&mdash;" if score is None else str(int(score))
        cards.append(
            f"<div class=\"summary-card band-{escape(slug(band))}\">"
            f"<span class=\"summary-axis\">{escape(text(axis_index[axis_key]['label']))}</span>"
            f"<span class=\"summary-score\">{value}</span>"
            f"<span class=\"summary-band\">{escape(text(summary.get(f'{axis_key}_band_label')))}</span>"
            f"<span class=\"summary-basis\">Mean of {scored} scored "
            f"{'section' if scored == 1 else 'sections'}</span>"
            f"<p class=\"summary-question\">{escape(text(axis_index[axis_key]['question']))}</p>"
            "</div>"
        )

    excluded = []
    if int(summary.get("sections_not_applicable", 0)):
        excluded.append(f"{int(summary['sections_not_applicable'])} not applicable to this property")
    if int(summary.get("sections_undetermined", 0)):
        excluded.append(f"{int(summary['sections_undetermined'])} undetermined")
    excluded_html = (
        f"<p class=\"summary-note\">Excluded from both means: {escape(', '.join(excluded))}.</p>"
        if excluded
        else ""
    )

    return (
        "<div class=\"summary-cards\">" + "".join(cards) + "</div>"
        "<p class=\"summary-warning\">These two figures are deliberately not combined. "
        "A property can be well documented and in recorded poor condition, or the reverse, "
        "and one number cannot say which.</p>"
        f"{excluded_html}"
    )


def render_guide() -> str:
    cards = "".join(
        f"<div class=\"guide-card\"><h3>{escape(title)}</h3>"
        + "".join(f"<p>{body}</p>" for body in paragraphs)
        + "</div>"
        for title, paragraphs in GUIDE_CARDS
    )
    return (
        f"<div class=\"guide-grid\">{cards}</div>"
        f"<p class=\"guide-note\">{escape(EXAMINATION_NOTE)}</p>"
    )


def render_bands_legend(axis_index: dict[str, Any]) -> str:
    blocks = []
    for axis_key in ("condition", "disclosure"):
        axis = axis_index[axis_key]
        items = "".join(
            f"<span class=\"legend-item\">"
            f"<span class=\"legend-swatch band-{escape(slug(entry['band']))}\"></span>"
            f"{escape(text(entry['label']))} <small>{int(entry['floor'])}+</small>"
            "</span>"
            for entry in axis["bands"]
        )
        blocks.append(
            "<div class=\"legend-block\">"
            f"<span class=\"legend-axis\">{escape(text(axis['label']))}</span>"
            f"<div class=\"legend-items\">{items}</div>"
            "</div>"
        )
    return f"<div class=\"legend\">{''.join(blocks)}</div>"


def render_details(metrics: dict[str, Any]) -> str:
    source = metrics.get("source", {})
    cohort = metrics.get("cohort", {})
    rows = [
        ("Metrics generated", text(metrics.get("generated_at"))),
        ("Layer 3 schema", text(metrics.get("schema_version"))),
        ("Layer 1 schema", text(source.get("layer1_schema_version"))),
        ("Layer 2 schema", text(source.get("layer2_schema_version"))),
        ("Evidence generated", text(source.get("extraction_generated_at"))),
        ("Analysis generated", text(source.get("analysis_generated_at"))),
        ("Evidence records", source.get("evidence_record_count")),
        ("Documents", source.get("document_count")),
        ("Property type", text(cohort.get("property_type"))),
        ("Year built", cohort.get("year_built")),
        ("County", text(cohort.get("county"))),
    ]
    cells = "".join(
        f"<div class=\"detail\"><span>{escape(label)}</span><b>{escape(str(value))}</b></div>"
        for label, value in rows
        if value not in (None, "")
    )
    return f"<div class=\"details\">{cells}</div>"


def render_html(metrics: dict[str, Any]) -> str:
    axis_index = metrics["axis_index"]
    address = text(metrics.get("property", {}).get("address")) or "Property"

    scored = [row for row in metrics["sections"] if row["applicability"] == "applies"]
    unscored = [row for row in metrics["sections"] if row["applicability"] != "applies"]

    section_cards = "".join(render_section_card(row, axis_index) for row in scored)
    unscored_html = ""
    if unscored:
        cards = "".join(render_section_card(row, axis_index) for row in unscored)
        unscored_html = (
            "<section id=\"not-scored\"><h2>Not Scored</h2>"
            "<p class=\"section-intro\">These sections were excluded from both scores. "
            "A section whose subject does not exist is not a gap in the package.</p>"
            f"<div class=\"section-grid\">{cards}</div></section>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(address)} - Buyer Guidance Metrics</title>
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
  /* Condition bands run green to red: this axis reports recorded adversity. */
  --clear: #dcefe0;
  --clear-line: #9ec4a8;
  --minor: #eef1e4;
  --minor-line: #c9d3ae;
  --notable: #f7e4d6;
  --notable-line: #ddb894;
  --significant: #f6dcd8;
  --significant-line: #d99c93;
  /* Disclosure bands run blue to gray: a different axis needs a different
     family, so a thin package is never mistaken for a damaged house. */
  --thorough: #dde9f4;
  --thorough-line: #a8c4de;
  --adequate: #e8eef3;
  --adequate-line: #bccdd9;
  --thin: #eeeae2;
  --thin-line: #cfc4b0;
  --sparse: #e6e3dd;
  --sparse-line: #b9b2a6;
}}
* {{ box-sizing: border-box; }}
body {{
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  background: var(--bg);
  color: var(--ink);
  line-height: 1.45;
}}
header {{
  padding: 32px max(24px, calc((100vw - 1100px) / 2)) 20px;
  border-bottom: 1px solid var(--line);
  background: var(--panel);
}}
h1 {{ margin: 0 0 8px; font-size: clamp(26px, 4vw, 38px); }}
.subtitle {{ margin: 0; color: var(--muted); }}
main {{ max-width: 1148px; margin: 0 auto; padding: 24px; }}
section {{ margin: 0 0 34px; }}
h2 {{ margin: 0 0 12px; font-size: 21px; }}
h3 {{ margin: 0; font-size: 16px; }}
h4 {{ margin: 14px 0 6px; font-size: 13px; color: var(--accent); }}
.section-intro {{ margin: 0 0 14px; color: #46525a; font-size: 13px; }}

.summary-cards {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}}
.summary-card {{
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 16px 18px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--panel);
}}
.summary-axis {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.07em;
  text-transform: uppercase;
}}
.summary-score {{ font-size: 42px; font-weight: 750; line-height: 1.05; }}
.summary-band {{ font-size: 14px; font-weight: 650; }}
.summary-basis {{ color: var(--muted); font-size: 12px; }}
.summary-question {{
  margin: 8px 0 0;
  padding-top: 8px;
  border-top: 1px solid rgba(32, 38, 42, 0.10);
  color: #46525a;
  font-size: 12px;
  line-height: 1.45;
}}
.summary-warning {{
  margin: 14px 0 0;
  padding: 11px 13px;
  border: 1px solid var(--accent-soft);
  border-left: 3px solid var(--accent);
  border-radius: 6px;
  background: var(--accent-soft);
  color: #1f4a44;
  font-size: 13px;
}}
.summary-note {{ margin: 10px 0 0; color: var(--muted); font-size: 12px; }}

.section-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
  gap: 12px;
}}
.section-card {{
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
}}
.section-card.unscored {{ background: #f2f1ed; }}
.section-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 12px;
}}
.axes {{ display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }}
.axis-cell {{ display: flex; flex-direction: column; gap: 4px; min-width: 0; }}
.axis-name {{
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}}
.axis {{
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
}}
.axis-score {{ font-size: 25px; font-weight: 750; line-height: 1.1; }}
.axis-band {{ font-size: 11px; line-height: 1.3; }}
.axis-cap {{
  font-size: 10px;
  font-style: italic;
  opacity: 0.75;
  border-bottom: 1px dotted currentColor;
  cursor: help;
}}
.axis-unscored {{ background: #f4f3ef; color: var(--muted); }}
.axis-unscored .axis-score {{ color: #a8afaa; }}

/* Band colours are a presentation mapping of the band slug in the artifact.
   The model decides which band a score falls in; this only paints it. */
.band-clear {{ background: var(--clear); border-color: var(--clear-line); }}
.band-minor {{ background: var(--minor); border-color: var(--minor-line); }}
.band-notable {{ background: var(--notable); border-color: var(--notable-line); }}
.band-significant {{ background: var(--significant); border-color: var(--significant-line); }}
.band-thorough {{ background: var(--thorough); border-color: var(--thorough-line); }}
.band-adequate {{ background: var(--adequate); border-color: var(--adequate-line); }}
.band-thin {{ background: var(--thin); border-color: var(--thin-line); }}
.band-sparse {{ background: var(--sparse); border-color: var(--sparse-line); }}

.examination, .applicability {{
  flex: 0 0 auto;
  padding: 3px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  font-size: 11px;
  font-weight: 700;
}}
.examination-examined {{ background: #e4f0e7; border-color: #a9c9b1; color: #2c5638; }}
.examination-partially-examined {{ background: #f2ece0; border-color: #d4c4a6; color: #6b5734; }}
.examination-documented-only {{ background: #f6e6e2; border-color: #ddb2a8; color: #7d3f33; }}
.examination-not-examined {{ background: #ebe9e4; border-color: #c6c0b5; color: #5b564d; }}
.applicability-not-applicable {{ background: #eceee9; border-color: #d0d4cd; color: #5c6560; }}
.applicability-undetermined {{ background: #efedf6; border-color: #cac3e0; color: #514a72; }}
.applicability-reason {{ margin: 0; color: var(--muted); font-size: 12px; }}

.counts {{ margin: 11px 0 0; color: var(--muted); font-size: 12px; }}

/* Key factors: a continuous quantity, shown in the source's own units. */
.factor-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(230px, 1fr));
  gap: 12px;
}}
.factor-card {{
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 15px 17px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--panel);
}}
.factor-name {{
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}}
.factor-value {{ font-size: 36px; font-weight: 750; line-height: 1.05; }}
.factor-value small {{
  margin-left: 6px;
  color: var(--muted);
  font-size: 13px;
  font-weight: 650;
}}
.factor-qualifier {{ color: #46525a; font-size: 12px; }}
.factor-unavailable .factor-value {{ color: #a8afaa; }}
.factor-explain {{
  margin: 12px 0 0;
  padding: 11px 13px;
  border: 1px solid var(--accent-soft);
  border-left: 3px solid var(--accent);
  border-radius: 6px;
  background: var(--accent-soft);
  color: #1f4a44;
  font-size: 13px;
}}
.factor-table {{
  width: 100%;
  margin: 12px 0 0;
  border-collapse: collapse;
  font-size: 13px;
}}
.factor-table th {{
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 10px;
  text-align: left;
  text-transform: uppercase;
}}
.factor-table td {{ padding: 6px 8px; border-bottom: 1px solid #eeefeb; }}
.factor-table tr:last-child td {{ border-bottom: 0; }}
.factor-years {{ width: 96px; font-weight: 700; }}
.factor-basis, .factor-note {{ margin: 10px 0 0; color: var(--muted); font-size: 12px; }}

/* Coverage: expected components against those a professional examined. */
.coverage {{
  margin: 11px 0 0;
  padding-top: 10px;
  border-top: 1px solid #eeefeb;
}}
.coverage-head {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
}}
.coverage-label {{
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}}
.coverage-count {{ font-size: 13px; font-weight: 700; }}
.coverage-bar {{
  height: 5px;
  margin: 6px 0 0;
  border-radius: 999px;
  background: #e8e6e0;
  overflow: hidden;
}}
.coverage-bar span {{ display: block; height: 100%; border-radius: 999px; }}
.coverage-full .coverage-count {{ color: #2c5638; }}
.coverage-most .coverage-count {{ color: #46603a; }}
.coverage-half .coverage-count {{ color: #6b5734; }}
.coverage-few .coverage-count, .coverage-none .coverage-count {{ color: #7d3f33; }}
.coverage-full .coverage-bar span {{ background: #7aab88; }}
.coverage-most .coverage-bar span {{ background: #9db97f; }}
.coverage-half .coverage-bar span {{ background: #d4b573; }}
.coverage-few .coverage-bar span,
.coverage-none .coverage-bar span {{ background: #c98b7d; }}
.coverage-missing, .coverage-source {{
  margin: 7px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.4;
}}
.coverage-missing b, .coverage-source b {{ color: #46525a; }}
.layer2 {{ margin: 6px 0 0; font-size: 12px; color: #46525a; }}
.layer2-label {{
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}}

.trail {{ margin-top: 12px; }}
.trail > summary {{
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  cursor: pointer;
  list-style: none;
}}
.trail > summary::-webkit-details-marker {{ display: none; }}
.trail > summary:focus {{ outline: none; }}
.trail-label {{
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}}
.trail-toggle {{ color: var(--accent); font-size: 12px; font-weight: 650; }}
.trail > summary:hover .trail-toggle {{ text-decoration: underline; }}
.trail-body {{ padding-left: 10px; border-left: 1px solid var(--line); }}
.deductions {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
.deductions th {{
  padding: 4px 6px;
  border-bottom: 1px solid var(--line);
  color: var(--muted);
  font-size: 10px;
  text-align: left;
  text-transform: uppercase;
}}
.deductions td {{ padding: 5px 6px; border-bottom: 1px solid #eeefeb; vertical-align: top; }}
.deductions tr:last-child td {{ border-bottom: 0; }}
.ded-points {{ width: 52px; font-weight: 700; white-space: nowrap; }}
.ded-count {{ width: 84px; color: var(--muted); white-space: nowrap; }}
.ded-capped {{
  display: inline-block;
  margin-left: 5px;
  padding: 1px 5px;
  border-radius: 999px;
  background: #eceee9;
  font-size: 9px;
  font-weight: 700;
  text-transform: uppercase;
}}
.no-deductions {{ margin: 0; color: var(--muted); font-size: 12px; }}

.guide-grid {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
  gap: 12px;
}}
.guide-card {{
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--panel);
}}
.guide-card p {{ margin: 0 0 8px; color: #323b3f; font-size: 13px; }}
.guide-card p:last-child {{ margin-bottom: 0; }}
.guide-note {{ margin: 12px 0 0; color: var(--muted); font-size: 12px; font-style: italic; }}

.legend {{ display: grid; gap: 10px; }}
.legend-block {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px; }}
.legend-axis {{
  min-width: 172px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}}
.legend-items {{ display: flex; flex-wrap: wrap; gap: 12px; }}
.legend-item {{ display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }}
.legend-item small {{ color: var(--muted); }}
.legend-swatch {{
  width: 13px;
  height: 13px;
  border: 1px solid var(--line);
  border-radius: 3px;
}}

.details {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
  gap: 8px;
}}
.detail {{
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: 8px;
  background: var(--panel);
}}
.detail span {{
  color: var(--muted);
  font-size: 10px;
  font-weight: 700;
  text-transform: uppercase;
}}
.detail b {{ font-size: 13px; font-weight: 650; word-break: break-word; }}

@media (max-width: 640px) {{
  .axes {{ grid-template-columns: 1fr; }}
  .legend-axis {{ min-width: 0; flex: 0 0 100%; }}
}}
</style>
</head>
<body>
<header>
  <h1>Buyer Guidance Metrics</h1>
  <p class="subtitle">{escape(address)}</p>
  <p class="subtitle">Two parallel measures across {int(metrics['property_summary']['sections_total'])} sections &middot; not combined into one score</p>
</header>
<main>
<section id="summary"><h2>Property Summary</h2>{render_summary(metrics)}</section>
<section id="key-factors"><h2>Key Factors</h2>
<p class="section-intro">Quantities the documents state outright, reported in the units the source
uses rather than converted to a score.</p>
{render_key_factors(metrics)}</section>
<section id="how-to-read"><h2>How To Read These Scores</h2>{render_guide()}</section>
<section id="bands"><h2>Score Bands</h2>{render_bands_legend(axis_index)}</section>
<section id="sections"><h2>By Section</h2>
<p class="section-intro">Each section carries both measures independently. Open the deductions to see
how a score was reached; every point removed is listed with its reason.</p>
<div class="section-grid">{section_cards}</div></section>
{unscored_html}
<section id="details"><h2>Report Details</h2>{render_details(metrics)}</section>
</main>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render the Layer 3 guidance HTML from property_metrics.json.",
    )
    parser.add_argument("metrics_path", help="Path to property_metrics.json")
    parser.add_argument("html_path", nargs="?", help="Output HTML path")
    args = parser.parse_args()

    metrics_path = Path(args.metrics_path)
    if not metrics_path.is_file():
        print(f"error: no such file: {metrics_path}", file=sys.stderr)
        return 1

    with metrics_path.open(encoding="utf-8") as handle:
        metrics = json.load(handle)

    expected = "3.0"
    found = text(metrics.get("schema_version"))
    if found != expected:
        print(
            f"error: expected a Layer 3 metrics artifact (schema {expected}), found {found or 'none'}",
            file=sys.stderr,
        )
        return 1

    out_path = (
        Path(args.html_path)
        if args.html_path
        else metrics_path.with_name("property_guidance_report.html")
    )
    out_path.write_text(render_html(metrics), encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
