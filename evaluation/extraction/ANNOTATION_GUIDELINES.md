# Milestone 1 — Human Annotation Guidelines (`ANNOTATION_GUIDELINES.md`)

Purpose: Establish independent, unbiased human ground-truth references (`gold_reference.json`) for `reference_based` evaluation and `reference_free` judge calibration.

---

## 1. Blind Pre-Extraction Protocol

1. **Annotate BEFORE viewing model output:** Read the authorized PDF directly (including rendered page images for scanned pages, DocuSign stamps, and flattened checkboxes) and record ground truth before inspecting `extraction.json`.
2. **Record exact scope:** If annotating a page sample rather than a full document, explicitly record `annotated_pages` (1-based physical PDF page numbers) so recall denominators match the annotated scope.

## 2. What to Label

For each annotated page, record:
1. **Document Metadata:** `document_type`, `document_date`, `inspection_date`, `signature_date`, `report_number`, `ocr_required`, `completeness`.
2. **Expected `P0` Attributes (all explicitly stated values):**
   - Property/cohort baseline (`year_built`, `living_area`, `postal_code`, `county`).
   - Major systems (`roof_age`, `roof_material`, `roof_installation_year`, `hvac_age`, `hvac_installation_year`, `central_ac_present`, `water_heater_age`, `water_heater_installation_year`, `electrical_panel_amperage`, `water_supply_type`, `sewage_system_type`).
   - WDO (`active_termite_infestation_reported`, `fumigation_recommended`, `wdo_section_1_present`, `termite_section_1_cost`).
   - HOA (`hoa_monthly_fee`, `hoa_reserve_balance`, `hoa_reserve_funded_percent`, `hoa_total_units`).
   - NHD (`hazard_flood_zone`, `hazard_fire_vhfhsz`, `hazard_seismic_fault_zone`, `hazard_seismic_liquefaction`).
3. **Expected `P1` Material Facts & Attributes:**
   - Material defects, safety hazards, structural/foundation/plumbing/sewer findings, inspection limitations/inaccessible areas, Section II costs, HOA special assessments/litigation/rental restrictions, solar lease/UCC status, seller-disclosed water intrusion/unpermitted work/claims.
   - Note any material fact that has no key in `ontology/attribute_ontology.yaml` as `G_ONTOLOGY_GAP` (still expected in `evidence_records`).
4. **Expected `P2` Exclusions:**
   - Do NOT require boilerplate warranties, statutory pamphlet text, regulatory agency addresses, or cosmetic maintenance tips.

## 3. Labeling Rules for Tricky Cases

- **Checkboxes & DocuSign:** Verify visually on rendered pages. An unchecked `Subterranean Termites [ ]` box on a complete WDO report means `active_termite_infestation_reported = false` only when the form explicitly lists and leaves all termite boxes unchecked while marking findings elsewhere.
- **Missing vs Negative:** Never label an unmentioned feature as `false` or `0`. Omit it from expected attributes.
- **Seller Awareness vs Physical Truth:** Label seller `"No"` answers with `reported_by: seller`, `statement_polarity: negates`, `subject_existence: not_addressed` (unless the question asks whether the feature exists, e.g., solar panels).
- **Quotes vs Line Items vs Paid Invoices:** Record `amount_scope` (`total` vs `line_item_of_total` vs `standalone`) and `financial_status` (`quoted` vs `authorized` vs `paid`). Never sum line items into a new attribute if no total is printed.
- **Unreadable Pages:** Flag illegible scans/handwriting as `S_SOURCE_UNREADABLE` rather than guessing values.

## 4. Adjudication & Storage

- Disagreements between two annotators (or between human and LLM judge) are resolved by recording the final adjudicated value and logging any irreducible ambiguity as `U_EVAL_UNCERTAINTY`.
- Store all real-property `gold_reference.json` files strictly inside Git-ignored `data/evaluation/`.
