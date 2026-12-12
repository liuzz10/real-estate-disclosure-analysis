---
name: hatch-home-evidence-extractor
description: Extract Layer 1 evidence from California residential real-estate disclosure packages for Hatch Home. Use when Codex needs to review TDS, SPQ, AVID, inspections, WDO/pest reports, title, NHD, HOA, insurance, solar, permit, MLS, repair, advisory, or transaction documents and produce source-traceable property_evidence.json plus property_evidence_report.html without risk analysis, buyer recommendations, offer strategy, or legal conclusions.
---

# Hatch Home Evidence Extractor

## Purpose

Convert a complete real-estate disclosure package into a concise, standardized, source-traceable evidence dataset.

Answer only: **What do the documents say?**

Do not answer: what it means, whether the property is risky, what the buyer should do, what the buyer should offer, whether someone violated disclosure law, or which conflicting source is correct.

## Required Outputs

Create both files near the reviewed disclosure package unless the user specifies another output directory:

- `property_evidence.json` - canonical source of truth
- `property_evidence_report.html` - human-readable presentation generated from the JSON

The HTML report should use these top-level sections, in this order: Property Metadata, Documents Reviewed, Disclosure Forms, Inspection Reports, Repair / Work Authorizations, HOA Documents, Solar / Energy Documents, Title / Public Records, NHD / Hazard / Statutory Advisories, Permit / Government Records, Insurance Documents, MLS / Listing Materials, Transaction Forms, and Other / Unclear Documents. Organize extracted evidence primarily by source document category, not by seller/professional/source-type buckets. For example, SPQ/TDS/AVID records belong under Disclosure Forms, inspection and WDO observations under Inspection Reports, HOA records under HOA Documents when present, solar records under Solar / Energy Documents, title records under Title / Public Records, and NHD/advisory records under NHD / Hazard / Statutory Advisories. Preserve seller/professional attribution inside each evidence card as metadata.

The HTML report should include a left-side section directory / table of contents with Property Metadata, Documents Reviewed, and each document-category section. Each directory item should link to a stable section anchor. On narrow screens, render the directory as a compact top navigation instead of a left column.

In the HTML Property Metadata section, render overview cards in fixed rows when fields are present: row 1 is Address, Year Built, and Type; row 2 is Living Area and Lot Size; row 3 is Beds, Baths, and Stories; row 4 contains other overview fields such as APN, Garage, HOA, and Title Vesting as separate cards.

Default output location:

- If the input is a folder of disclosure documents, create `<input-folder>/home-disclosure-analysis/`.
- If the input is a set of files from the same folder, create `<common-parent-folder>/home-disclosure-analysis/`.
- If the input files come from multiple folders, create the output in the current project folder and state why.
- If output files already exist, create a timestamped subfolder such as `home-disclosure-analysis/run-YYYYMMDD-HHMMSS/` unless the user explicitly asks to overwrite.

The HTML must be generated from `property_evidence.json` with `scripts/render_report.py`. Do not reread the source PDFs/documents to write the HTML.

## Required References And Scripts

- Read `references/evidence_taxonomy.md` before extracting evidence.
- Use `schemas/property_evidence.schema.json` as the canonical JSON contract. Produce `schema_version: "1.2"`.
- Run `scripts/validate_evidence.py <output-dir>/property_evidence.json` before rendering.
- Run `scripts/render_report.py <output-dir>/property_evidence.json <output-dir>/property_evidence_report.html` after validation succeeds.

### Optional tools

`scripts/` uses only the standard library so that anyone can run it. The helpers
in `tools/` need third-party packages and are therefore kept separate. Each
addresses a different way a PDF can resist reading, and they are not
interchangeable:

- **`tools/extract_form_checkboxes.py`** — for a **flattened form**, which has a
  text layer but has lost its AcroForm fields. Text extraction yields a bare run
  of `X` marks with no row or column, so a TDS or SPQ answer cannot be read at
  all. The tool attributes each mark to a checkbox by geometric containment,
  because on these forms a mark can sit almost equidistant between the Yes and No
  captions and nearest-label matching is a coin flip. Requires `pdfplumber`.
- **`tools/backfill_semantic_fields.py`** — adds the schema 1.2 fields
  `statement_polarity` and `subject_existence` to an extraction produced under
  1.1, from an annotations file, so an existing package need not be re-extracted.

Neither tool applies to a **scanned document**, which has no text layer at all
and must be read visually as described in the workflow below. A tool that parses
a text layer returns nothing for a scanned page, which is easy to mistake for an
empty document.

## Layer 1 Boundary

Keep evidence types separate. Preserve who said what.

Do not:

- assign risk levels or condition scores
- estimate future repair costs, CapEx, or offer credits
- provide buy/don't-buy recommendations
- infer causation unless explicitly stated by the source
- resolve contradictions or decide which source is correct
- turn seller statements into verified facts
- accuse any party of fraud, lying, concealment, or false disclosure
- infer insurability, code compliance, repair completion, permit finaling, or title clarity from adjacent facts

Examples:

- If a seller states a bathroom leak occurred in 2022, write: `Seller reported a bathroom leak in 2022.`
- If an inspector observes moisture staining below a bathroom, store that separately as an inspector observation.
- Do not automatically combine those into a single verified water-damage event.

## Workflow

1. Inventory the full package.
   - Review every available disclosure, advisory, inspection, title, HOA, solar, permit, MLS, repair, and transaction document.
   - Assign stable IDs: `DOC-001`, `DOC-002`, etc.
   - Record document type, title, dates, authors, page count, OCR status, quality, completeness, and whether each document is property-specific, transaction-specific, standard advisory, duplicate, or unclear.
   - **A scanned document must be read visually, page by page.** Some packages deliver a WDO report, a work authorization, or a signed statutory form as page images with no text layer. A text-extraction tool returns nothing for these, and treating that emptiness as an absent document is a serious error: one package's entire termite report, including its Section I / Section II findings and a $6,305 itemised cost breakdown, existed only as images. Set `ocr_status` to record which documents were read this way, and never record a scanned document as empty or missing.

2. Extract property overview.
   - Capture available address, APN, property type, year built, living area, lot size, bedrooms, bathrooms, stories, garage, HOA status, zoning, and title vesting.
   - Use exactly `"none"` for unavailable fields.
   - Preserve materially different values rather than choosing one unless a document explicitly establishes an authoritative value.

3. Extract material evidence.
   - Use the categories and statement types in `references/evidence_taxonomy.md`.
   - Create one atomic record for each materially meaningful fact, statement, observation, opinion, recommendation, record, amount, or contract term.
   - Keep observations, opinions, recommendations, quotes, authorizations, completed repairs, permit records, clearances, and warranties separate unless they are truly the same source fact.
   - Classify `category` and `subcategory` by what the evidence is about, not who said it. Do not use `seller_disclosures` as a category.
   - Keep `subcategory` as a subject/topic dimension only. Do not use it for document type, report classification, workflow status, or action status such as `section_i`, `further_inspection`, `repair_authorization`, or `clearance`.
   - Use `related_topics`, `location`, `component`, `claim_response`, `claim_certainty`, `source_classifications`, `item_number`, `inspection_status`, `repair_events`, and `quoted_amounts` as independent metadata dimensions.
   - Record `county` and `postal_code` as their own fields, transcribed from the address the documents state — the county without the word "County", the ZIP without its +4 extension. Never infer a county from a city name. A later comparison layer forms cohorts by county and ZIP: construction practice and disclosure custom both vary by county, so a cohort that cannot be geographic is much weaker.
   - Use `claim_certainty` for certainty expressed by the source and `extraction_confidence` for confidence in the extraction. Do not merge these concepts.
   - Set `statement_polarity` from what the source does with the subject of the record. This is a transcription of the sentence, not a judgement about the property:
     - `affirms` — the source states the subject is present, occurred, or was observed.
     - `negates` — the source states it is absent or did not occur, in **any** wording. Cover every form the report uses, not only a leading "no": `absence of`, `ruled out`, `neither ... nor`, `free of`, `showed none`, `: none`, `were not found`.
     - `conditional` — the source raises it hypothetically or as a future possibility: `if`, `may`, `risk of`, `in the event of`, `to prevent`.
     - `describes` — the record states a characteristic, identification, material, requirement, or rule without asserting presence or absence.
     - `none` — the record carries no subject a polarity could apply to.
     Downstream layers score concerns from this field. A record wording an absence in a form the field does not capture will be read as an observed defect.
   - Set `subject_existence` for whether a source addressed the existence of the feature the record is about:
     - `reported_present` — a source states the feature exists.
     - `reported_absent` — a source was asked whether the feature exists and answered no. Use this **only** when the question is about existence. A seller answering no to a question about a *problem with* a feature is `not_addressed`, because that answer says nothing about whether the feature is there.
     - `not_addressed` — the record does not speak to existence.
     `reported_absent` transcribes a statement and never asserts the feature is truly absent. Downstream layers use it to skip scoring a section whose subject does not exist, so a property with no solar system is not marked down for an unexamined solar system.
   - Set `inspection_status` from what the report says about coverage of this subject, not from whether the record sounds positive. `inspected` means the subject was examined and the record reports the result; `partially_inspected`, `not_inspected`, `not_tested`, and `inaccessible` each record a stated limit on that examination. Downstream layers measure inspection coverage from this field alone, so a record whose status is left `none` is counted as neither examined nor limited.
     - A stated limit on part of a subject makes the status `partially_inspected` or `inaccessible`, not `inspected`. A record can be about a component the report did examine while also stating that some of it was obstructed: "solar panels restrict the inspection of the roofing below these components" reports on a roof that was walked and a region of that roof that was not. The status describes the coverage the record itself states, so the limit wins over the surrounding examination. Ask what the report established about the obstructed part, not whether the larger component was visited.
     - Disclaimer wording is a stated limit, and is how reports usually word one. Treat phrases like "we make no representation of this area", "not covered by this inspection", "excluded from this report", "unable to determine", "no access was available", and "beyond the scope of this inspection" as recording a limit even where the sentence never says "not inspected". A report rarely announces what it skipped; it disclaims it.
     - Recording the disclaimer in `recommendation` does not record the limit. `recommendation`, `further_inspection_recommended`, and `specialist_recommended` capture what the source asked for next. Only `inspection_status` carries coverage, and it is the only field Layer 3 reads for it, so a limit filed solely as a recommendation is a limit no later layer can see.
   - Deduplicate repeated facts by attaching multiple sources to the same evidence record only when doing so does not hide a meaningful source, date, location, component, certainty, classification, or attribution difference.
   - Preserve materially different statements as separate records and connect them with `evidence_relationships` when useful.
   - Keep `raw_source_text` short, only long enough to preserve nuance and traceability.

4. Record explicit amounts only.
   - Include only amounts stated in documents, such as repair authorizations, contractor estimates, loan terms, HOA dues, special assessments, taxes, or solar purchase prices.
   - Do not create AI repair estimates.
   - Use parent/child amount fields to prevent double-counting totals and line items.

5. Record source differences neutrally.
   - Detect conflicting or different statements, inconsistent values, date differences, missing confirmations, and unclear source discrepancies.
   - Add temporal context and difference basis where useful.
   - Do not resolve the difference.
   - Set `resolution` to `"none"`.

6. Record missing information only when supported.
   - Add missing-information records only when the documents reference or imply a specific absent document or confirmation.
   - Examples: WDO clearance not provided, solar payoff letter missing, permit final missing, HOA reserve study referenced but absent.
   - Use `missing_type` and `expectation_basis` to show what is missing and why the package supports expecting it.
   - Do not invent missing requirements from general real-estate knowledge.

7. Build `property_evidence.json`.
   - Follow `schemas/property_evidence.schema.json`.
   - Use exact dates as `YYYY-MM-DD`.
   - Use numeric JSON values for known numeric amounts.
   - Use exactly `"none"` for unavailable scalar values.
   - Use `[]` for unavailable list-valued metadata such as `related_topics`, `location`, `component`, `source_classifications`, `evidence_relationships`, `repair_events`, and `system_components`.
   - Ensure every referenced document ID and evidence ID exists.
   - Populate top-level `hoa` as a normalized convenience object when supported, but keep material HOA facts in `evidence_records`.
   - Populate top-level `repair_events` only for documented actual repairs, improvements, remediation events, or clearly defined proposed work.
   - Populate top-level `system_components` only when documents support equipment/component details.

8. Validate and render.
   - Run `scripts/validate_evidence.py property_evidence.json`.
   - Fix validation errors before continuing.
   - Run `scripts/render_report.py property_evidence.json property_evidence_report.html`.
   - Do not add information to the HTML that is absent from the JSON.

## Final QA

Before completing a run, verify:

- every document was inventoried
- all materially important findings were extracted
- every scanned document was read visually rather than recorded as empty, and `ocr_status` reflects how each was read
- seller reports remain seller reports
- professional observations remain professional observations
- subject categories describe the evidence topic rather than the source/speaker
- raw subcategories describe property subjects/topics, not source labels or workflow states
- recommendations are separate from observations
- claim response, claim certainty, and extraction confidence are not conflated
- `statement_polarity` reflects how the source words the statement, including absences phrased without a leading "no"
- `subject_existence` is `reported_absent` only where a source was asked whether the feature exists, never where it was asked about a problem with the feature
- `inspection_status` records what the report says about coverage, and is not left `none` on a record that reports an examination or its limits
- `inspection_status` is not `inspected` on a record that also states a limit, including one worded as a disclaimer, and such a limit is not filed only in `recommendation`
- location and component arrays are present, even when empty
- source-native classifications and item numbers are preserved where stated
- related atomic facts are connected with `evidence_relationships` rather than merged
- repair events do not treat recommendations, quotes, authorizations, invoices, payments, completions, permits, finals, and clearances as interchangeable
- quoted amounts are not AI estimates
- quoted amount parent/child relationships prevent double-counting
- conflicts are preserved but not resolved
- meaningful missing documents are recorded
- missing-information records include a package-supported expectation basis
- source document IDs and page numbers are preserved when available
- duplicate evidence is minimized
- unavailable data uses `"none"`
- JSON validates successfully
- HTML was generated only from JSON
- HTML is concise and does not show large blocks of unhelpful `"none"` values

Primary product principle: extract everything materially important, say no more than the evidence supports, and structure it so later layers can reason over it reliably.
