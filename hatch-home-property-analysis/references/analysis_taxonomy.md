# Hatch Home Property Analysis Taxonomy

Use this reference for Layer 2 reports generated from `property_evidence.json`.

## Section Order

Render sections in this order:

1. `Property Metadata`
2. `How To Read This Report`
3. `Key Findings`
4. `Property Quality Overview`
5. `Open Questions / Unresolved Information`
6. `Cross-Document Differences`
7. Category sections, in the category order listed below
8. `Report Details`

`How To Read This Report` comes immediately after `Property Metadata`, so a first-time reader learns the vocabulary before meeting any finding. Keep it compact: explain status colors, finding counts versus supporting evidence counts, evidence strength labels, repair/cost signal meaning, certainty versus extraction confidence, source differences, open questions, and amount kinds. It must state that status and colors are reading aids describing the documents, not a property rating, recommendation, or legal conclusion.

`Key Findings` follows `How To Read This Report` and is the main first-pass buyer summary. Generate roughly 3-8 findings depending on the property; do not force a fixed number. Prefer `significant_concern` and `unresolved` findings, then `notable`. Each entry shows a buyer-readable title, a 1-2 sentence summary, analytical status, affected category or categories, evidence strength, a documented repair/financial signal when relevant, and source-traceable evidence references. Never include recommendations, requests, referrals, or negotiation language.

`Property Quality Overview` follows Key Findings and summarizes every rendered category with a house-style map. It is a visual system-level index of where material findings are concentrated; it does not replace Key Findings. Each node shows the category name, its analytical status label, and either a distinct finding count or a short explanatory phrase; a document-stated quoted-work amount may appear as an additional line. Node color reflects analytical status, never a raw count of concern evidence records. Physical property systems appear inside/on the house, with Roof / Attic and Solar associated with the roof. External record categories such as Permits / Renovations, HOA, and Property Identity / MLS appear on the left; external context categories such as Title / Liens / Taxes, Natural Hazards / Environmental, and Other appear on the right. Use only node background and border color; do not add a colored left-side stripe. Include a compact status legend. Treat the map as a reading index, not a recommendation, risk rating, or legal conclusion.

`Open Questions / Unresolved Information` follows the overview and describes important matters the provided documents do not establish, drawn from `missing_information` and unresolved `source_differences`. Keep it descriptive: state that a confirmation was not identified. Do not convert an open question into an instruction such as "Request this from the seller."

`Cross-Document Differences` follows Open Questions and surfaces only material differences between sources. Do not repeat minor wording variations. Preserve both statements and do not decide which source is correct unless the evidence itself establishes the resolution.

Add `How To Read This Report` immediately after `Property Metadata`, before `Key Findings`. See the section-order note above for its required contents.

HTML reports should include a section directory / table of contents listing every section above in report order, each linking to a stable section anchor. For category entries, show a small status dot colored by analytical status. Do not show red numeric issue-count badges. On narrow screens, render the directory as a compact top navigation instead of a left column.

Do not display generation timestamps prominently in the property header. Put `Evidence data generated` from Layer 1 `extraction_metadata.generated_at` and `Analysis generated` from the Layer 2 render time in the final `Report Details` section. The buyer-facing header may state counts such as documents analyzed, source-traceable evidence records, and analytical findings.

In `Property Metadata`, render cards in fixed rows when fields are present: row 1 is Address, Year Built, and Type; row 2 is Living Area and Lot Size; row 3 is Beds, Baths, and Stories; row 4 contains other overview fields such as APN, Garage, HOA, and Title Vesting as separate cards.

Category order:

1. Structure / Foundation
2. Roof / Attic
3. Exterior / Site / Drainage
4. Water / Moisture
5. Plumbing
6. Electrical
7. HVAC
8. Water Heater
9. Interior / Appliances
10. WDO / Pest
11. Solar
12. Permits / Renovations
13. Title / Liens / Taxes
14. HOA
15. Natural Hazards / Environmental
16. Safety / Compliance
17. Property Identity / MLS
18. Other

Only show empty sections if the user explicitly requests a fixed outline.

## Category Mapping

- `Structure / Foundation`: `structure`, `foundation`
- `Roof / Attic`: `roof_attic`
- `Exterior / Site / Drainage`: `exterior`, `site`, `grading_drainage`, `boundaries_encroachments`, `accessory_structures`, `adu`
- `Water / Moisture`: `water_moisture`, `mold`
- `Plumbing`: `plumbing`, `sewer_septic`, `utilities`
- `Electrical`: `electrical`
- `HVAC`: `hvac`
- `Water Heater`: `water_heater`
- `Interior / Appliances`: `interior`, `appliances`, `windows_doors`, `fireplace_chimney`, `pool_spa`
- `WDO / Pest`: `wdo_pest`
- `Solar`: `solar`
- `Permits / Renovations`: `permits_renovations`, `code_violations`
- `Title / Liens / Taxes`: `title`, `easements`, `liens_encumbrances`, `taxes_assessments`, `occupancy_tenancy`, `legal_disputes`
- `HOA`: `hoa`, `insurance` when it is HOA master insurance
- `Natural Hazards / Environmental`: `natural_hazards`, `seismic`, `fire_wildfire`, `environmental`, `lead`, `asbestos`, `neighborhood_nuisances`
- `Safety / Compliance`: `safety_compliance`
- `Property Identity / MLS`: `property_identity`, `mls_property_marketing`
- `Other`: `other` and any unmapped categories

## The Finding Model

Layer 2 distinguishes **evidence records** from **analytical findings**. Layer 1 evidence stays atomic; Layer 2 clusters related evidence into a smaller number of buyer-facing findings. One underlying property issue may have many supporting evidence records, and the buyer should see one finding rather than several unrelated problems.

A finding carries `finding_id`, `title`, `primary_category`, `related_categories`, `status`, `summary`, `evidence_strength`, `repair_cost_signal`, `evidence_ids`, `repair_event_ids`, and `amount_ids`.

Cluster evidence using, in order: explicit `evidence_relationships`; records placed in tension by a material `source_difference`; records tied to the same repair event; same category plus same location/component; and same category plus same meaningful subcategory.

Clustering happens only in Layer 2. Never merge Layer 1 evidence records, and never change Layer 1 semantics to make the Layer 2 presentation easier.

## Analytical Status Taxonomy

Every finding and every category carries exactly one status:

- `significant_concern`: evidence documents a materially meaningful adverse condition, defect, active issue, significant deterioration, safety issue, infestation, or leak.
- `notable`: matters to a buyer but does not by itself justify calling the condition a significant concern, such as an older system, limited inspection, maintenance-sensitive condition, historical issue, or non-critical defect.
- `favorable`: affirmative evidence of a favorable condition or completed outcome.
- `neutral_context`: factual or descriptive information without meaningful positive or negative implication, such as system type, foundation type, title vesting, roof material, or a district designation.
- `unresolved`: the documents do not reconcile an important issue, contain materially different statements, or lack the confirmation needed to establish current status.
- `not_applicable`: the category does not apply. Render as `N/A` with a short reason such as `No HOA indicated`. Never treat `not_applicable` as favorable merely because a count is zero.

Card and badge color follows status for badges, dots, and the Property Quality Overview nodes: Significant Concern is strong red, Notable is a pale clay/terracotta reading as a step down from that red, Unresolved is a visually distinct purple/blue-gray, Favorable is green, Neutral / Context is white/gray, and N/A is neutral gray. Keep the palette restrained; avoid an alarmist report. A category with many low-materiality records must not automatically become dark red, while a category with one highly material finding may reasonably become Significant Concern.

Finding cards are an exception: they carry no status tint and no border. Every finding already states its status in words on a badge, so tinting the card encodes the same thing twice and turns a list of findings into a heat map. Render finding cards as one uniform neutral surface and reserve card-level color change for hover feedback, so color there means only "you are pointing at this". Status remains fully legible from the badge.

Yellow/amber is a separate axis and belongs to repair and cost evidence only — the `Repair / Cost Evidence` chip and the `Repair Recommended` label on the specific record that carries the recommendation. Never assign yellow to an analytical status, and do not propagate a repair recommendation up to tint a whole finding card.

## Concern Classification Rules

Do not classify a fact as a problem merely because the seller answered "Yes", a system exists, an alteration occurred, a document contains a cost, a system has an age, or financing existed historically.

These are neutral facts or context, not concerns:

- The property has solar panels.
- Seller is aware of renewable-energy improvements.
- The roof structure can support the solar loading if properly installed.
- Seller is aware alterations were made.

A genuine Solar concern is closer to: seller/MLS materials describe the system as owned with no balance or lien, while purchase documents reference GoodLeap financing and current payoff confirmation was not identified. Classify that as `unresolved`.

## Seller Statements Are Not Confirmation

Do not translate "seller reports no awareness of a defect" into "looks okay", and do not classify it as `favorable`. Seller disclosure statements describe seller knowledge; they are not professional confirmation that a system is defect-free.

Write `Seller disclosure: Seller reported no known structural/system defects.` rather than `Looks okay: Seller reported no awareness of structural defects.`

When professional inspection evidence identifies defects, keep the professional findings separately visible and let category status reflect the complete evidence set. Seller statements retain their provenance.

## Counting Rule

Counts shown to a buyer are counts of distinct Layer 2 findings, never counts of evidence records. Prefer `3 findings` over `Issues: 7`. A secondary label such as `12 supporting evidence` is allowed but must not be the primary number. Use `supporting evidence`, not `supporting records`: "records" is internal bookkeeping language, and "evidence" is a mass noun, so the wording is identical for 1 or many.

## Summary Language

Each category starts with `Category Summary`. Write it for readers with no disclosure or real-estate experience. Keep each paragraph to no more than two sentences, use plain language, and avoid raw inspection item-number lists or unexplained WDO/inspection classifications. Synthesize the evidence into buyer-readable statements rather than concatenating the first few evidence records. When a paragraph cites evidence records, show compact superscript-style `EV-###` markers at the paragraph's upper right. Keep the final `Evidence mix` line.

Use semantically accurate group labels, and omit any group with no content:

```text
Professional Findings
Documented Findings
Seller-Reported Information
Favorable Evidence
Relevant Context
Documented Repair / Cost Evidence
Unresolved Information
Source Differences
```

Do not use `Looks okay`, `Problems noted`, `Repair or money signals`, or `Other context`.

Before the Category Summary, render a compact status strip with no separate heading. Do not use star ratings or `n/5` scores anywhere in the buyer-facing report; a display such as `Foundation 1/5` wrongly implies that an engineer objectively rated the foundation. The strip shows:

- `Status`: one analytical status label.
- `Findings`: the count of distinct Layer 2 findings, with a secondary `n supporting evidence` label.
- `Evidence Strength`: `strong`, `moderate`, `limited`, or `mixed` — as a label, never stars. Base it on professional versus seller-only sources, number of independent supporting sources, source clarity, direct observation versus indirect statement, material source conflict, and missing confirmation. Use `mixed` when strong documents materially disagree. Extraction confidence is a separate Layer 1 concept and must not be conflated with Evidence Strength.
- `Repair / Cost Evidence`: the `repair_cost_signal` value with a document-stated amount when present, such as `Quoted — $19,040`.

`No-Repair Confidence` is removed. Do not estimate confidence that a system will or will not require repair. Use `repair_cost_signal` to describe only what the documents establish: `none_documented`, `repair_mentioned`, `repair_recommended_by_source`, `quoted`, `authorized`, `completed`, `status_unknown`, or `not_applicable`. When a completion claim is not confirmed by the package, prefer `status_unknown` over `completed`.

Treat these values as JSON-derived evidence summaries, not risk scores, advice, or recommendations.

Good summary language:

- "Professional Findings: hallway shower pan leakage, master bath shower-head leak, and missing dishwasher drain loop."
- "Seller-Reported Information: seller reported no known defects in listed plumbing items."
- "Documented Repair / Cost Evidence: WDO Section I authorization total and line items."
- "Source Differences: seller reports no known pest issues, while WDO records list termite, beetle, and fungus/dryrot items."
- "Unresolved Information: a WDO clearance document is not identified in the JSON."
- "Roof/attic records describe solar panels restricting inspection below the panels, an old/high-maintenance roof, incorrectly installed attic insulation, and attic water stains described as active or unresolved."

If a section has both reassuring and concerning evidence, state both. For example:

> Seller disclosures report no known roof defects, while inspection records describe an old/high-maintenance roof and attic water stains.

If a section has no favorable records, do not invent one. Start with documented observations or context instead.

Avoid:

- recommendations
- instructions
- risk scores
- legal conclusions
- predictions
- source-resolution language such as "the seller was wrong" or "the inspector is correct"

## Evidence Tags

Show these fields when present:

- `statement_type`
- `reported_by`
- `claim_response`
- `claim_certainty`
- `extraction_confidence`
- `source_classifications`
- `location`
- `sources`

In each category section's Evidence subsection, group evidence cards by `subcategory` when meaningful subcategory values are present. Preserve JSON order within each group. If a section has no meaningful subcategory values, render the ungrouped evidence-card grid. Treat subcategory grouping as display structure only; do not recategorize evidence or infer a new property condition from the subcategory label.

Render each subcategory group as a clear reading unit:

- group badge: Issue, Note, Favorable, Context, or Mixed, derived from the records in the group
- group title: human-readable subcategory label
- group count: number of evidence records
- no group-level summary; keep summarization at the category-level Category Summary and keep factual detail in the evidence cards

Use whitespace, vertical rhythm, and card spacing to show which information belongs together. Avoid horizontal divider lines in the Evidence subsection and inside evidence cards; keep table grid lines only where needed for structured tables.

## Evidence Drill-Down

Prioritize the analysis in the default reading experience while preserving all detailed evidence and source traceability. For each finding, show the title, a short buyer-readable synthesis, and a collapsible evidence control that names the contributing source types and the supporting-evidence count, such as `Home Inspection + WDO Report - 4 supporting evidence`.

Detailed evidence lives inside the findings. Do not render a standalone Evidence subsection alongside them: the findings already expose those same cards, and repeating them makes the reader appear to face the same records twice. Render an Evidence grid only as a fallback, when a category holds evidence records but no finding lists that category as its `primary_section`. Inside a category the drill-down is the primary path to evidence, so open it by default; in Key Findings, where the same finding reappears in its own category, keep it closed.

Use `<details>` / `<summary>` or another accessible collapsible pattern. Expanded evidence exposes evidence ID, normalized fact, source excerpt, statement type, reported by, certainty, extraction confidence, location/component, source-native classification, document ID, and page. Never remove detailed evidence from the HTML: every Layer 1 record must stay reachable somewhere in the report.

Preserve the hierarchy `Evidence -> Finding -> Category -> Property-level overview` with source traceability throughout, so the report remains auditable. The purpose is not to hide evidence but to establish a clear reading hierarchy across three depths: Key Findings plus the overview for a five-second read, category and finding summaries for a thirty-second read, and the evidence drill-down for deep review.

Treat `statement_type` as source/evidence nature, not section category.

Visually encode evidence cards without changing the facts:

- Use a soft red card with an `Issue` badge only for **material** concerns — leaks, damage, active stains, termite/WDO items, safety issues, missing/incorrect installation, a source `repair` or Section I/II classification.
- Use a softer clay card with a `Note` badge for **notable** observations: an older system, an age statement, a limited/inaccessible inspection, a source `further_inspection` / `monitor` / `deferred_cost` priority. These matter to a buyer but the documents have not established a defect, so labelling them `Issue` overstates what the source said.
- Use a soft green card for favorable records, such as seller-reported no known issue, passed/completed/paid records, or clearly favorable solar/title facts such as no balance, no lien, no PPA, and owned system.
- Use the default card for objective context that is neither a problem nor an advantage, such as system type, property identity, ordinary public-record facts, or descriptive measurements.

A record's tone must follow its `concern_tier`: `material` maps to the concern tone, `notable` to the attention tone. Never collapse the two into one label — an age statement rendered as `Issue` reads as a defect the documents never established. A subcategory group badge reports the strongest tone it contains, so a group of notable records reads `Note`, not `Issue`.

Use only card background and border color for concern/favorable emphasis. Do not use colored left-side vertical stripes on evidence cards.

Evidence card headings should omit leading source attribution when possible, because Type, Reported By, and source tags already show attribution. For example, render "Home inspector stated solar panels restrict inspection of roof areas below the panels..." as "Solar panels restrict inspection of roof areas below the panels...". Do not make unknown, no-awareness, or response-based statements read as verified affirmative facts.

Use different tag colors for different metadata fields so Type, Reported By, Response, Certainty, Confidence, Location, and Source Class are quickly scannable. Do not render Category, Component, Item, or Inspection as evidence-card tags by default.

Render the concise evidence finding before metadata tags. Place raw source text, source recommendations, notes, metadata tags, and source chips below the finding so metadata supports the fact instead of interrupting it.

Common examples:

- `seller_report`: seller disclosure or seller questionnaire
- `inspector_observation`: home/WDO/specialist inspection observation
- `professional_opinion`: engineer or other professional opinion
- `permit_record`: permit or inspection record
- `contract_term`: agreement, loan, warranty, or contract term
- `title_record`: preliminary title or recorded title item
- `nhd_record`: NHD/public-record hazard item
- `mls_statement`: MLS/listing statement

## Structured Items

Attach structured items to category sections:

- `repair_events`: by `related_evidence_ids`, `sources`, or component/category match
- `quoted_amounts`: by `category` and `sources`
- `system_components`: by `category` and `related_evidence_ids`
- `source_differences`: by referenced `evidence_ids`
- `missing_information`: by `category` or `referenced_by`

Do not treat proposed work, authorization, invoice, payment, completion, permit, and clearance as interchangeable.

For `quoted_amounts`, separate total/standalone amounts from itemized line items:

- Put amounts with `scope_relationship: total` or `standalone`, no parent, and not `included_in_parent` under `Totals / Standalone Amounts`.
- Put amounts with `scope_relationship: line_item_of_total`, a `parent_amount_id`, or `included_in_parent: true` under `Itemized Amounts`.
- Show `Scope` and `Parent` so readers can see which line items roll up to a parent total.
- State that itemized amounts may already be included in a parent total and should not be double-counted.

Distinguish amount kinds in buyer-facing summaries and never combine unrelated dollar values into a single "cost exposure." Label each amount by what it is:

```text
$19,040   Documented repair quote        (WDO Section I quoted work)
$24,104   Historical system cost         (solar system purchase)
$150,000  Loan / deed-of-trust amount    (recorded equity line)
$8,420    Property tax
```

These are materially different kinds of amounts. Do not imply that all of them are current buyer costs, and do not sum them.

## Layer 2 Boundary Examples

Layer 2 answers what the collected evidence indicates about the property. It must not answer what the buyer should do next. Recommendations, requests, specialist referrals, negotiation suggestions, contingency strategy, repair requests, credits, and offer strategy belong to the Action / Recommendation Layer (Layer 3).

Never generate wording such as `Buyer should...`, `Recommend getting...`, `Ask seller...`, `Request...`, `Obtain...`, `Negotiate...`, `Consider credit...`, `Consult...`, `Before closing...`, or `Before removing contingency...`. Never assign Buy/Don't Buy, deal-breaker status, offer adjustment, negotiation strategy, contingency recommendation, or buyer action priority.

Allowed:

> The WDO records include Section I items and a related work authorization. The JSON does not identify a WDO clearance document.

Not allowed:

> Buyer should demand WDO clearance before closing.

Allowed:

> Seller disclosures report no known plumbing defects, while inspection records describe plumbing-related observations.

Not allowed:

> The seller failed to disclose plumbing defects.

Allowed:

> Current payoff confirmation was not identified.

Not allowed:

> Request current payoff or paid-in-full documentation.

## Validation

`scripts/validate_analysis.py` enforces the Layer 2 invariants:

- every Key Finding references supporting Layer 1 evidence
- finding evidence IDs, repair event IDs, and amount IDs all exist in Layer 1
- finding counts are counts of Layer 2 findings, not evidence records
- `not_applicable` categories are not rendered as favorable merely because a count is zero
- seller `no awareness` evidence alone does not create a favorable professional-condition finding
- neutral existence facts do not create concern findings
- unresolved findings identify the actual discrepancy or missing confirmation
- no Layer 2 generated text contains buyer-action or recommendation language
- quoted and historical amounts remain correctly distinguished
- no amount is double-counted when line items belong to a parent total

