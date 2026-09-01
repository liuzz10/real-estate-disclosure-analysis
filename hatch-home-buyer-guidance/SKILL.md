---
name: hatch-home-buyer-guidance
description: Turn Hatch Home Layer 1 `property_evidence.json` plus Layer 2 `property_analysis.json` into a Layer 3 buyer guidance artifact that scores each property section on two parallel axes — recorded condition and disclosure completeness — never blended into one number, plus buyer-facing follow-up items and, once a corpus exists, cohort percentile ranking. Use when Codex needs the layer that is allowed to rank, prioritize, and recommend, after `hatch-home-property-analysis` has produced its analysis.
---

# Hatch Home Buyer Guidance

## Purpose

Turn a validated Layer 2 `property_analysis.json`, paired with the Layer 1 `property_evidence.json` it was built from, into a Layer 3 guidance artifact.

Layer 1 answers: **What do the documents say?**

Layer 2 answers: **What does the collected evidence indicate about this property?**

Layer 3 answers: **How does this package compare, and what follows from it for a buyer?**

Layer 3 is the first and only layer permitted to score, rank, prioritize, and recommend. Layers 1 and 2 forbid this because their job is to report what the documents contain; comparing one package against another is a different question and it requires a number. That responsibility is confined here.

Layer 3 must still NOT: estimate repair costs, decide which conflicting source is correct, state legal conclusions, or advise on offer price and negotiation strategy.

## Inputs And Outputs

Inputs, both required:

- `property_evidence.json` from `hatch-home-evidence-extractor`, schema `1.1`
- `property_analysis.json` from `hatch-home-property-analysis`, schema `2.0`

Layer 3 reads both and writes to neither.

Extract the metrics:

```bash
python3 scripts/extract_metrics.py /path/to/property_evidence.json
```

The Layer 2 analysis is read from `property_analysis.json` beside the evidence file unless a second path is given:

```bash
python3 scripts/extract_metrics.py /path/to/property_evidence.json /path/to/property_analysis.json --out /path/to/property_metrics.json
```

Check the guards themselves:

```bash
python3 scripts/extract_metrics.py --self-test
```

### Input pairing is refused, not warned

Layer 2 finding fields point into Layer 1 by `evidence_id`. Pairing an analysis with a re-extracted evidence file misresolves those pointers silently, so `check_pairing()` compares `source.evidence_record_count` and `source.extraction_generated_at` and exits non-zero on a mismatch. Re-run Layer 2 against the evidence file rather than overriding this.

## The Layer 3 Metrics Artifact

`extract_metrics.py` writes `property_metrics.json` (schema `3.0`). It is the **sole data source for the Layer 3 HTML**: the renderer computes nothing, so every number a reader sees is present in this file and can be audited against it.

Top-level keys:

- `property_summary` — the two axis scores for the property, their bands, and how many sections were scored on each
- `sections` — one row per Layer 2 section: applicability, Layer 2's own status wording, record counts, and the two axes with their full deduction trails
- `axis_index` — axis labels, the question each axis answers, and the band thresholds; presentation values the renderer reads instead of deriving
- `cohort` — `property_type`, `year_built`, `county`, recorded for future percentile ranking
- `source` — a fingerprint of both inputs

## Two Parallel Axes

Every scored section carries two independent scores. **They are never averaged into a single figure.**

| Axis | Question | Bands |
|---|---|---|
| `condition` | What do the documents record about the state of this section? | clear / minor / notable / significant |
| `disclosure` | How well documented is this section? | thorough / adequate / thin / sparse |

They answer different questions and routinely disagree. A section nobody inspected scores well on condition simply because no problem was written down — which is exactly the false signal a blended number would hide. Reporting both side by side forces the reader to see that an unexamined section is not a sound one.

A worked example from a real package: an HOA section scored `condition 98 / disclosure 13` — 45 evidence records, but zero professional observations, ten open questions, and four unresolved findings. Averaged, that becomes a middling 55 and the documentation problem disappears.

Never introduce a combined score, an overall grade, or a single star rating. When a caller asks for "the score", give both.

## Applicability: Missing Counts Against, Absent Does Not

Missing information deducts from the disclosure axis. That is deliberate and is the point of the axis: a buyer comparing two reports needs to know which one left more unanswered.

But a section whose subject does not exist must never be scored as a gap. A property with no HOA has no HOA documents to be missing; deducting for that would rank a complete package below an incomplete one.

Applicability therefore has three states, not two, because "the documents establish this feature is absent" and "no document mentions it either way" are different situations:

| State | Meaning | Scored? |
|---|---|---|
| `applies` | The section applies to this property | Both axes |
| `not_applicable` | Layer 2 marked the category `not_applicable` | Neither |
| `undetermined` | No evidence either way for a section that may genuinely not exist | Neither |

Section classes in `guidance_model.py` decide which state silence produces:

- `UNIVERSAL_SECTIONS` — every dwelling has a structure, a roof, plumbing, wiring. Silence here is `applies`, and therefore a documentation gap.
- `CONDITIONAL_SECTIONS` — solar, HOA, HVAC, water heater, permits. Silence here is `undetermined`, never a deduction.
- `RECORD_ONLY_SECTIONS` — title, hazards, identity, other. These describe paperwork around the transaction, not the dwelling, so they carry **no condition axis at all**: a title report cannot be in poor repair, and scoring its condition would invent a signal.

A Layer 2 `not_applicable` status is always honoured. Never re-derive applicability from a property field such as `property_type`; Layer 2 already decided and a second rule here would drift.

## Scoring Rules

A score is `100` less every deduction, floored at `0`. Deductions are emitted alongside the score in `deductions`, so **every lost point is attributable**. An unexplained number cannot be argued with, and a buyer comparing two properties has to be able to see why they differ.

Each deduction kind has a per-occurrence point value and a **cap**. Caps are not cosmetic: without them the most thoroughly inspected property ranks last, because a long inspection report produces more notes than a short one. Ten notes are worse than one, but not ten times worse. A deduction that hit its cap is marked `capped: true`.

Weights live in `CONDITION_WEIGHTS` and `DISCLOSURE_WEIGHTS`. Two disclosure deductions are structural rather than per-occurrence:

- `no_evidence` — a section that applies but has no evidence at all
- `no_professional_observation` — records exist but none is an inspector, specialist, or permit record

The second matters because a seller answering "no" records the limit of the seller's knowledge, not a professional finding of absence. Without this deduction a package of nothing but seller checkboxes would score as well as one containing an inspection. Layer 1 carries that distinction and the disclosure axis has to preserve it.

Weights are judgement calls and will need tuning as the corpus grows. Change them in `guidance_model.py` and re-extract; never hand-edit `property_metrics.json`.

### Coverage measures examination, not verdict

A record can state a conclusion about a section without examining any of its
expected components, and such a record correctly contributes no coverage. On one
package a roof inspection reported "the roof appears to be vulnerable to leakage
and is beyond practical repair" — an unambiguous and serious finding, and
`concern_tier` reads it as material — yet its coverage was 0 of 6, because the
sentence addresses none of the covering, drainage, flashing, structure,
ventilation, or insulation individually.

That is the intended behaviour. Coverage answers "how much of this section did
someone look at", which is a different question from "how bad is it". A verdict
belongs to the condition axis; the components a reader would expect to see
examined belong to coverage. Conflating them would let a single damning sentence
count as a thorough inspection.

## Architecture

Layer 3 separates semantics from presentation, exactly as Layer 2 does. Keep them separate.

- `scripts/guidance_model.py` holds every judgement: applicability rules, section classes, deduction weights and caps, band thresholds, record classification. It contains no HTML and no file I/O.
- `scripts/extract_metrics.py` reads the two inputs, groups them by section, and writes the artifact.
- The renderer, when built, reads `property_metrics.json` and its own fixed constants. **Nothing else.**

### The renderer contract

The Layer 3 HTML renderer must derive no value about the property. Scores, bands, deduction labels, axis descriptions, and applicability reasons are all present in the artifact. Mapping a band slug to a CSS class is presentation; deciding which band a score falls in is semantics and belongs in the model.

The HTML generates no data. If the renderer needs a value, add it to the artifact in `guidance_model.py` and re-extract.

### Section assignment belongs to Layer 2

Layer 3 groups records by the `section` value in `evidence_display`, findings by `primary_section`, and differences by their `sections` list. It never reassigns a record to a different section. The taxonomy is Layer 2's, and a second mapping here would drift from the report the reader has in front of them.

Likewise, read tone from `evidence_display[].tone` and category status from `categories[].status`. Layer 2's `category_status()` applies a materiality gate that can downgrade a category holding a `significant_concern` finding, so the category status and its findings legitimately differ; re-deriving either here would contradict the Layer 2 report.

All scripts use only Python standard-library modules and never modify the input JSON.

## Cohort Ranking

`cohort` records `property_type`, `year_built`, and `county` but no percentile is computed yet. A percentile is only meaningful among comparable properties: a 2016 condominium and a 1950s detached house do not share a structure baseline, and most of a condominium's envelope is association property that never appears in a unit inspection.

Sample size governs what may be reported:

| N in cohort | Permitted output |
|---|---|
| under 15 | Rank position only, with N stated — "2nd of 6" |
| 15 to 40 | Tercile or quartile band, no precise figure |
| over 40 | Percentile, with N stated |

Never present a percentile without its cohort definition and N. A precise-looking figure drawn from eight properties implies precision the data does not carry.

## Guidance Boundary

Layer 3 is the advisory layer, but the boundary moved rather than disappeared.

Allowed:

- Score and band each section on the two axes.
- Rank a section against a stated cohort, subject to the sample-size rules above.
- Derive follow-up items from Layer 2 `open_questions`, unresolved findings, and source differences.
- Prioritize those items, stating the basis for the priority.
- Name the kind of professional a documented open question would ordinarily be directed to.

Do not:

- Blend the two axes, or publish any single overall grade.
- Estimate repair costs, credits, or dollar exposure at any granularity.
- Decide which conflicting source is correct — that remains open in every layer.
- State legal conclusions, or advise on offer price, contingency strategy, or negotiation.
- Assert that a section is sound because nothing adverse was recorded. Absence of a record is a disclosure fact, not a condition fact, and the two axes exist to keep them apart.
- Add facts from source PDFs or outside knowledge. Layer 3 uses only the two JSON inputs.

## Known Limitation: Documented About Versus Examined

A section can accumulate professional records that discuss it without any of them examining it. A roof described only by a reserve study and an inspector's "this was not inspected, no representations are made" limitation currently scores well on disclosure, because the records are professional and numerous.

This is a genuine false signal: **"someone wrote about X" is not "someone examined X."** Left unfixed, ranking rewards a package for declining to inspect. A limitation-aware metric that reads Layer 1 `subcategory` values such as `inspection_limitations` is the intended fix; until it lands, treat a high disclosure score on a section whose records are limitation statements as unverified.

## Workflow

1. Confirm both inputs exist and that Layer 2 was run with `--emit-analysis`.
2. Run `scripts/extract_metrics.py`; a pairing mismatch is an error, not a warning.
3. Read `property_metrics.json` and confirm each section's applicability state is defensible for this property.
4. Confirm the two axes are reported separately everywhere they appear.
5. Confirm no combined score, overall grade, cost estimate, or negotiation advice was introduced.
6. Run `scripts/extract_metrics.py --self-test` after changing any weight, cap, or section class.

## Validation Requirements

`--self-test` enforces that a conditional section with no evidence is `undetermined` rather than a deduction; that a Layer 2 `not_applicable` is honoured; that a universal section with no evidence still `applies`, so an undocumented roof reads as a gap; that a section with nothing recorded scores full marks on condition while scoring poorly on disclosure, proving the axes are independent; that seller-only documentation scores below an inspected section; that deduction caps hold and a capped deduction is marked; that the deductions account exactly for the score; and that records-only sections carry no condition score.

Add a case to `run_self_test()` whenever a weight, cap, or section class changes.

## Script Notes

No Layer 3 script may hardcode a property-specific literal — a city, a vendor, a dollar amount, a year, or a sentence copied from one disclosure package. Such a rule silently stops matching on the next property. Derive everything from the two JSON inputs plus domain-generic patterns.

When a score looks wrong, fix the weights or rules in `guidance_model.py` and re-extract. Never hand-edit `property_metrics.json`, and never change Layer 1 or Layer 2 semantics to make a Layer 3 number come out differently.
