---
name: hatch-home-property-analysis
description: Analyze Hatch Home Layer 1 `property_evidence.json` files into a buyer-facing property analysis HTML report built on first-class analytical findings. Use when Codex needs to create a second-layer analysis report from evidence extracted by `hatch-home-evidence-extractor`, organized into key findings, a category status overview, open questions, cross-document differences, and per-category detail with full evidence drill-down, without action plans, buyer recommendations, risk scores, offer strategy, or legal conclusions.
---

# Hatch Home Property Analysis

## Purpose

Turn a validated Layer 1 `property_evidence.json` into a Layer 2 category-based analysis report.

Layer 1 answers: **What do the documents say?**

Layer 2 answers: **What does the collected evidence indicate about this property?**

Layer 2 must NOT answer: **What should the buyer do next?**

Recommendations, requests, specialist referrals, negotiation suggestions, contingency strategy, repair requests, credits, and offer strategy belong to the future Action / Recommendation Layer (Layer 3).

Do not recommend actions, assign risk levels, estimate costs, resolve contradictions, or give legal/offer advice.

## Inputs And Outputs

Input:

- `property_evidence.json` from `hatch-home-evidence-extractor`, schema version `1.1`.

Default output:

- `property_analysis_report.html` next to the input JSON unless the user specifies an output path.

Use `scripts/render_analysis_report.py` for the default deterministic HTML:

```bash
python3 scripts/render_analysis_report.py /path/to/property_evidence.json
```

To specify an output path:

```bash
python3 scripts/render_analysis_report.py /path/to/property_evidence.json /path/to/property_analysis_report.html
```

Validate the derived analysis:

```bash
python3 scripts/validate_analysis.py /path/to/property_evidence.json
```

To also write the derived analysis as JSON for downstream layers:

```bash
python3 scripts/render_analysis_report.py /path/to/property_evidence.json report.html --emit-analysis
```

## The Layer 2 Analysis Artifact

`--emit-analysis` writes `property_analysis.json` (schema `2.0`) beside the input unless a path is given. It carries the analysis and everything needed to present it:

- `findings`, `key_finding_ids`, `categories`, `property_synthesis`, `open_questions`, `cross_document_differences`, `counts`
- `evidence_display` — per evidence record: `heading`, `tone`, `tone_label`, `bucket`, `repair_recommended`, `section`, `concern_tier`
- `amount_display` — per amount: `kind`, `kind_label`, `is_itemized`, `section`
- `section_index` — the fixed taxonomy: section `order`, `labels`, `physical` sections, and `category_to_section`
- `source` — a fingerprint of the Layer 1 input

Both artifacts come from one `build_analysis()` call in a single run, so the JSON and the HTML can never disagree about the same package. Do not add a separate command that renders HTML from a previously written JSON.

`source` records the Layer 1 `schema_version`, `extraction_generated_at`, `evidence_record_count`, and `document_count`. A consumer that pairs this file with a re-extracted `property_evidence.json` must compare those values first: finding fields such as `evidence_ids` are pointers into Layer 1, and a stale pairing misresolves them silently.

Layer 3 reads `property_evidence.json` and `property_analysis.json` and writes to neither. Read category status from `categories`, never by inferring it from the findings it contains: `category_status()` applies a materiality gate that downgrades a category holding a `significant_concern` finding to `notable` unless the evidence is weighty, so the two can legitimately differ.

When findings are wrong, fix `scripts/analysis_model.py` and regenerate. Never hand-edit `property_analysis.json`, and never change Layer 1 semantics to make Layer 2 output easier.

## Architecture

Layer 2 separates semantics from presentation. Keep them separate.

- `scripts/analysis_model.py` derives the analysis: findings, category rollups, statuses, repair/cost signals, evidence strength, open questions, cross-document differences, the property-level synthesis, and the presentation tables. It contains no HTML.
- `scripts/render_analysis_report.py` renders HTML from the two JSON inputs plus its own fixed constants.
- `scripts/validate_analysis.py` enforces the Layer 2 invariants.

### The renderer contract

The renderer draws the report from three inputs and nothing else:

1. Layer 1 `property_evidence.json` — factual content: normalized facts, source excerpts, citations, dates, amounts.
2. The Layer 2 analysis — every judgement: status, tone, bucket, strength, signals, headings, section assignment.
3. Its own constants — the fixed report scaffolding: section order, `REPORT_GUIDE_CARDS`, status legend, CSS, tone-to-CSS-class maps.

**The renderer decides nothing about the property.** It must not call the model's classification helpers — `concern_tier`, `is_favorable_record`, `record_bucket`, `has_repair_recommendation`, `amount_kind`, `evidence_tone`, `evidence_display_heading`, `attribution_prefixes` — and instead reads `evidence_display`, `amount_display`, and `section_index`. A second copy of a semantic rule in the renderer would eventually disagree with the emitted JSON, and the report and the artifact would describe the same package differently. `validate_analysis.py` enforces this as `[renderer-no-semantics]`.

Mapping a tone to a CSS class is presentation and belongs in the renderer. Deciding which tone a record has is semantics and belongs in the model.

`evidence_display` holds the buyer-facing heading for each evidence record, with redundant source attribution removed. Attribution prefixes are derived from the package's own `documents` titles/types and `reported_by` values — never hardcoded — so headings generalize to the next property.

All scripts use only Python standard-library modules and never modify the input JSON.

A regression fixture lives at `tests/fixtures/property_evidence.json`.

## The Finding Model

Layer 2 distinguishes **evidence records** from **analytical findings**. Layer 1 evidence stays atomic; Layer 2 clusters related evidence into a smaller number of buyer-facing findings. One underlying issue may have many supporting records, and the buyer should see one finding rather than several unrelated problems.

A finding carries `finding_id`, `title`, `primary_category`, `primary_section`, `related_categories`, `related_sections`, `status`, `summary`, `evidence_strength`, `repair_cost_signal`, `repair_cost_display`, `evidence_ids`, `repair_event_ids`, `amount_ids`, `difference_ids`, `missing_ids`, `material_evidence_count`, `supporting_evidence_count`, `safety_related`, and `source_types`. `finding_id` is minted during clustering and does not exist in Layer 1.

Clustering is implemented as a union-find over `evidence_id` values in `cluster_evidence()`, which merges in six passes:

1. Explicit `evidence_relationships`, restricted to the linking relationship types. Contradiction types link too: a disputed subject should read as one contested finding, not two unrelated problems.
2. Records placed in tension by a material `source_difference`.
3. Records tied to the same repair event via `related_evidence_ids`.
4. Same section plus identical normalized location/component.
5. Records with no location, grouped by section plus evidence role — the `record_bucket()` value (`professional_findings`, `documented_findings`, `seller_reported`, `favorable_evidence`, `relevant_context`), **not** subcategory. Layer 1 subcategory is a fine-grained topic tag that usually holds a single record, so clustering on it would leave the buyer with one near-duplicate finding per atomic record.
6. Consolidation: when a section still holds more than four clusters, its clusters are merged by dominant role so the section reads as a handful of findings rather than a mirror of the evidence table.

Clusters are ordered by their lowest Layer 1 record index, so finding IDs are stable across runs of the same input.

Because union-find is transitive, an aggressive pass can chain unrelated records into one finding. `_cluster_title()` guards the title against this by requiring a location to be shared by a substantial share of the cluster before it appears.

Clustering happens only in Layer 2. Never merge Layer 1 evidence records, and never change Layer 1 semantics to make the Layer 2 presentation easier. When clusters fragment — a repair quote separated from the condition it prices — the cause is usually missing Layer 1 linkage (`evidence_relationships`, `location`, `component`, or `related_evidence_ids`); fix the extractor and re-extract.

## Analytical Status Taxonomy

Every finding and category carries exactly one status: `significant_concern`, `notable`, `favorable`, `neutral_context`, `unresolved`, or `not_applicable`.

Finding status comes from `_cluster_status()`: a material adverse condition is `significant_concern` even when a confirmation is missing; otherwise a conflict or missing confirmation is `unresolved`, then `notable`, then `favorable`, then `neutral_context`.

Category status is **not** the maximum of its findings. `category_status()` applies a materiality gate: a category holding `significant_concern` findings stays `significant_concern` only when the evidence is safety-related, priced, or carries enough material records; otherwise it reads `notable`. Without this gate a thorough inspection report turns every system red and the report reads as alarmist.

A category can hold evidence records while every finding citing them clusters under a different `primary_section`. Reading only the findings would then print "No material concern identified" above evidence cards the model itself marked as concerns, so `category_status()` falls back to the records when the category has no finding of its own, applying the same materiality gate. `categories[].analyzed_in` names the findings elsewhere that cite those records, and the report points the reader there instead of looking empty.

`evidence_strength` is `mixed` whenever a material source difference is present — that check precedes the score-based `strong` / `moderate` / `limited` determination.

A `source_difference` is material when its `difference_type` is not a wording, formatting, rounding, or terminology variant and it carries a summary or topic.

Key Findings selects `significant_concern` and `unresolved` first, then `notable`, and tops up with `favorable` only to reach the minimum of three; the list is capped at eight by descending `_finding_weight()`.

Do not classify a fact as a problem merely because the seller answered "Yes", a system exists, an alteration occurred, a document contains a cost, a system has an age, or financing existed historically. "The property has solar panels", "Seller is aware of renewable-energy improvements", and "Seller is aware alterations were made" are context, not concerns.

Do not translate "seller reports no awareness of a defect" into "looks okay" or classify it as `favorable`. Seller statements describe seller knowledge, not professional confirmation. Public-record and advisory statements — NHD zone determinations, tax records, MLS facts — are neutral context even when the answer is "not in a hazard zone": an absent designation is not an affirmative favorable finding. Never render `not_applicable` as favorable; show `N/A` with a short reason such as `No HOA indicated`.

## Required Reference

Read `references/analysis_taxonomy.md` before creating or modifying a Layer 2 analysis report. It defines section order, category grouping, summary language, and prohibited conclusions.

## Analysis Boundary

Keep the report buyer-facing but non-advisory.

Allowed:

- Summarize what evidence exists within each property category.
- Distinguish no-issue seller reports from observed/documented issues.
- Identify seller reports, professional observations, permit records, contract terms, title records, MLS statements, and advisory/public-record items.
- Surface source differences and missing confirmations neutrally.
- Show explicit quoted amounts, repair events, system components, and source citations.

Do not:

- Say the buyer should do something.
- Recommend inspections, repairs, credits, renegotiation, closing conditions, or legal review.
- Label the home as good/bad/safe/unsafe or assign risk scores.
- Resolve which source is correct.
- Infer repair completion, permit finaling, payoff, insurability, code compliance, or title clarity unless the JSON directly states it.
- Add facts from source PDFs or outside knowledge. Layer 2 uses only the JSON.

## Report Structure

Render sections in this order: Property Metadata, How To Read This Report, Key Findings, Property Quality Overview, Open Questions / Unresolved Information, Cross-Document Differences, category sections, then Report Details. Move generation timestamps out of the header into Report Details; the header may state counts such as documents analyzed, evidence records, and analytical findings.

Immediately after Property Metadata, render a concise **How To Read This Report** section so a first-time reader learns the vocabulary before meeting any finding. Keep only the explanations readers need: status colors, finding counts versus supporting evidence counts, evidence strength labels, repair/cost signal meaning, certainty vs confidence, source differences, open questions, and amount kinds. Explain briefly that subcategory badges summarize the evidence mix inside the group. Omit long evidence-type or tag glossaries unless the user asks for them. State clearly that status and colors are reading aids describing the documents, not a property rating, recommendation, or legal conclusion.

After How To Read This Report, render **Key Findings** as the main first-pass buyer summary: roughly 3-8 findings, preferring `significant_concern` and `unresolved`, then `notable`. Each shows a buyer-readable title, a 1-2 sentence summary, status, affected categories, evidence strength, a repair/financial signal when relevant, and evidence references.

After the overview, render **Open Questions / Unresolved Information** describing what the documents do not establish, and **Cross-Document Differences** surfacing only material source disagreements. Both stay descriptive and never assign follow-up.

Add a **Property Quality Overview** section immediately after Key Findings. It should provide a high-level overview for every rendered category section using a house-style map. Each node shows the category name, its analytical status label, and either a distinct finding count or a short explanatory phrase; a document-stated quoted-work amount may appear as an extra line. Node color reflects analytical status, never a raw count of concern evidence records: Significant Concern is strong red, Notable is a pale clay/terracotta step down from that red, Unresolved is a distinct purple/blue-gray, Favorable is green, Neutral / Context is white/gray, and N/A is neutral gray. Yellow/amber is reserved for repair and cost evidence and must never be used for an analytical status. Note that finding cards themselves carry no status tint — status colour lives on badges, dots, and these overview nodes. Include a compact status legend. Roof / Attic and Solar stay associated with the roof. Use only the node's background and border color for the default state; do not add a colored left-side stripe. Place physical house systems inside/on the house and external/document-context categories such as HOA, Natural Hazards / Environmental, Title / Liens / Taxes, Permits / Renovations, Property Identity / MLS, and Other outside the house. Treat this as a reading index and evidence summary, not a recommendation, risk rating, or legal conclusion.

Add a concise **How To Read This Report** section immediately after Property Metadata, before Key Findings. See the section-order paragraph above for its contents.

Add a left-side section directory / table of contents for HTML reports. It should include Property Metadata, How To Read This Report, Key Findings, Property Quality Overview, Open Questions / Unresolved Information, Cross-Document Differences, each rendered category section, and Report Details, and each entry should link to that section anchor. For category entries, show a small status dot colored by analytical status. Do not show red numeric issue-count badges. On narrow screens, render the directory as a compact top navigation instead of a left column.

Do not display generation timestamps prominently in the header. Put `Evidence data generated` from Layer 1 `extraction_metadata.generated_at` and `Analysis generated` from the Layer 2 render time in the final `Report Details` section.

In the HTML Property Metadata section, render overview cards in fixed rows when fields are present: row 1 is Address, Year Built, and Type; row 2 is Living Area and Lot Size; row 3 is Beds, Baths, and Stories; row 4 contains other overview fields such as APN, Garage, HOA, and Title Vesting as separate cards.

Each category section starts with a short **Category Summary** before evidence details. Write it for readers with no disclosure or real-estate experience: use plain language, keep each paragraph to no more than two sentences, and avoid raw inspection item-number lists or unexplained WDO/inspection classifications in the opening summary. When a summary paragraph cites evidence records, render those references as compact superscript-style `EV-###` markers at the paragraph's upper right. Keep the final `Evidence mix` line.

Before the Category Summary, render a compact status strip without an extra heading. Do not use star ratings or `n/5` scores anywhere in the buyer-facing report; a display such as `Foundation 1/5` wrongly implies that an engineer objectively rated the foundation. The strip shows:

- `Status` as one analytical status label
- `Findings` as the count of distinct Layer 2 findings, with a secondary `n supporting evidence` label
- `Evidence Strength` as a label — `strong`, `moderate`, `limited`, or `mixed` — never stars
- `Repair / Cost Evidence` as the `repair_cost_signal` value with a document-stated amount when present, such as `Quoted — $19,040`

`No-Repair Confidence` is removed. Do not estimate confidence that a system will or will not require repair. Use `repair_cost_signal` to describe only what the documents establish: `none_documented`, `repair_mentioned`, `repair_recommended_by_source`, `quoted`, `authorized`, `completed`, `status_unknown`, or `not_applicable`. When a completion claim is not confirmed by the package, prefer `status_unknown` over `completed`.

Counts shown to a buyer are counts of distinct Layer 2 findings, never counts of evidence records. Prefer `3 findings` over `Issues: 7`.

Treat these values as JSON-derived evidence summaries, not risk scores, advice, or recommendations.

Use this section pattern:

1. Status strip
2. Category Summary
3. Findings
4. Related Repair Events
5. Explicit Financial Amounts
6. System Components
7. Source Differences
8. Missing Information

Detailed evidence lives inside each finding, not in a separate Evidence subsection. A standalone Evidence subsection would repeat the same cards the findings already expose, so the reader appears to face the same records twice. Render an Evidence grid only as a fallback, when a category holds evidence records but no finding lists it as `primary_section` — otherwise that category would show a status strip and summary with nothing behind them. In that fallback, lead with a short cross-reference from `categories[].analyzed_in` naming the finding elsewhere that analyzes those records, and link to it. Never remove detailed evidence from the HTML: every Layer 1 record must remain reachable somewhere in the report.

Category Summary uses semantically accurate group labels — `Professional Findings`, `Documented Findings`, `Seller-Reported Information`, `Favorable Evidence`, `Relevant Context`, `Documented Repair / Cost Evidence`, `Unresolved Information`, `Source Differences` — and omits any group with no content. Do not use `Looks okay`, `Problems noted`, `Repair or money signals`, or `Other context`. Synthesize rather than concatenating the first few evidence records.

Present detailed evidence as a collapsible drill-down per finding using `<details>` / `<summary>`, showing the contributing source types and the supporting-evidence count. Buyer-facing labels say `n supporting evidence` — "evidence" is a mass noun, so never render `evidences` or `n supporting records`. Inside a category section this drill-down is the primary path to evidence, so render it open by default; in Key Findings, where the same finding reappears in its own category, render it closed. Never remove detailed evidence from the HTML.

Within a fallback Evidence grid, group cards by `subcategory` when records in that category section have meaningful subcategory values. Keep the ungrouped card grid for sections where no evidence records have a meaningful subcategory. This grouping is a readability aid only; it must not change, rewrite, or reclassify the JSON evidence.

Render subcategory groups with a clear group header that includes the subcategory label, record count, and a muted Issue/Note/Favorable/Context/Mixed badge derived from the contained evidence cards. Do not render a separate group-level summary under subcategory headers; keep summary language in the category-level Category Summary and keep factual detail in the evidence cards.

Use whitespace, spacing, and group rhythm to express evidence grouping. Avoid horizontal divider lines inside the Evidence subsection or inside evidence cards unless a table requires grid lines.

In `Explicit Financial Amounts`, separate total/standalone amounts from itemized line items. Use `scope_relationship`, `parent_amount_id`, and `included_in_parent` to show whether a line item is included in a parent total and to avoid double-counting.

Never combine unrelated dollar values into a single "cost exposure." Label each amount by kind so a documented repair quote, a historical system cost, a loan / deed-of-trust amount, and a property tax stay visibly distinct. Do not imply they are all current buyer costs, and do not sum them.

The summary should mention, when present:

- specific no-issue or favorable records, such as seller-reported no known defects or passed/completed records
- specific seller-disclosed conditions or features
- specific professional/inspection observations or documented issues
- specific permit/title/contract/public-record items
- specific quoted/proposed work, stated amounts, or potentially cost-bearing records
- specific source differences
- specific missing confirmations

Evidence cards should use muted visual emphasis:

- concern/problem evidence: soft red card
- favorable/no-issue/passed evidence: soft green card
- neutral/objective context: default card

Use only card background and border color for concern/favorable emphasis. Do not use colored left-side vertical stripes on evidence cards.

Evidence card headings should be concise and should omit leading source attribution such as "Seller reported", "Home inspector stated", "NHD states", or "MLS remarks state" when the source is already shown in Type, Reported By, and source tags. Preserve the factual substance and do not turn unknown/no-awareness statements into affirmative facts.

Metadata tags should be color-coded by field label, such as Type, Reported By, Response, Certainty, Confidence, Location, and Source Class. Do not render Category, Component, Item, or Inspection as evidence-card tags by default.

Keep evidence card hierarchy calm: show the concise finding first, then the source excerpt and source-specific details, then metadata tags and document source chips at the bottom. Use a primary metadata row for Type, Reported By, Response, Certainty, and Confidence, and a lighter secondary row for Location and Source Class.

Use neutral phrasing:

- "Seller disclosures report no known plumbing defects, while inspection records describe plumbing-related observations."
- "The solar records include seller-reported ownership/no balance and a purchase agreement that identifies third-party financing."
- "The package includes a WDO work authorization, but no WDO clearance document is identified in the JSON."
- "Roof/attic records describe solar panels restricting inspection below the panels, an old/high-maintenance roof, incorrectly installed attic insulation, and attic water stains described as active or unresolved."

Avoid advisory phrasing:

- "Buyer should request..."
- "This is a red flag..."
- "Require seller to..."
- "Do not close until..."

## Workflow

1. Confirm the input is a Layer 1 `property_evidence.json`.
2. Read `references/analysis_taxonomy.md`.
3. Generate HTML from JSON only; never reread source PDFs.
4. Run `scripts/validate_analysis.py` and fix reported errors.
5. Ensure each section summary is neutral, source-traceable, and category-based.
6. Verify the report does not contain recommendations, action plans, offer strategy, legal conclusions, or risk scores.
7. Confirm no property-specific literal was introduced into the scripts; `[source-purity]` must pass.

## Validation Requirements

`scripts/validate_analysis.py` enforces: every Key Finding references supporting Layer 1 evidence; finding evidence, repair, and amount IDs all exist; finding counts are finding counts rather than evidence-record counts; `not_applicable` is never rendered as favorable; seller `no awareness` alone never creates a favorable finding; neutral existence facts never create concern findings; unresolved findings identify a real discrepancy or missing confirmation; no generated text contains buyer-action language; quoted and historical amounts stay distinct; and no amount is double-counted against a parent total.

It also enforces that every evidence record has a display heading (`[display-coverage]`); that headings never drop an unknown / no-awareness qualifier, so a hedged statement is not rewritten into an affirmative fact (`[display-preserves-hedging]`); that the presentation tables cover every record and amount the renderer will draw (`[display-tables]`); that the renderer makes no classification of its own (`[renderer-no-semantics]`); and that neither the model nor the renderer hardcodes a property-specific literal (`[source-purity]`).

Run `python3 scripts/validate_analysis.py --self-test` to check the guards themselves.

## Script Notes

`scripts/render_analysis_report.py` uses only Python standard-library modules and does not modify the input JSON.

No Layer 2 script may hardcode a property-specific literal — a city, a vendor, a dollar amount, a year, or a whole sentence copied from one disclosure package. Such a rule silently stops matching on the next property, leaving raw attribution in the report, and can rewrite a different sentence that merely looks similar. Derive presentation text from Layer 1 fields plus domain-generic patterns. `validate_analysis.py` enforces this as `[source-purity]`.

Keep reusable fixed report copy, such as `How To Read This Report`, in renderer constants such as `REPORT_GUIDE_CARDS`; use rendering helpers to turn those constants into HTML. Copy that describes the report itself is not property content and belongs in the renderer. Copy that describes the property belongs in the model, surfaced through the analysis.

When adding a value the renderer needs about a record — a tone, a badge, a grouping key — derive it in `analysis_model.py` and add it to the relevant presentation table. Do not compute it in the renderer, even when the rule looks trivial.

When changing heading or summary wording, regenerate the fixture report and diff it against the previous output. A change should touch only the records it was meant to touch.

The script produces a conservative default report. If the user wants a more editorial HTML, Codex may use the script output as a baseline, but any added text must still be supported by JSON fields and follow the Layer 2 boundary.
