# Extraction Rules (Milestone 1 — `mvp-0.1-draft`)

## 1. Identifiers and Cardinality
- `document_metadata.document_id`: always `"DOC-001"` for single-document M1 runs.
- `evidence_records[*].evidence_id`: sequential `"EV-001"`, `"EV-002"`, ... (unique within the artifact).
- `normalized_attributes[*].attribute_id`: sequential `"AT-001"`, `"AT-002"`, ... (unique within the artifact).
- `file_manifest.property_id`: owner-supplied grouping ID from `manifest.json`; never treat a folder name as a sourced property address.

## 2. Nulls, Dates, and Semantic `none`
- Unavailable scalar metadata/detail fields (`title`, `document_date`, `inspection_date`, `signature_date`, `source_organization`, `author`, `report_number`, `reported_by`, `item_number`, `recommendation`, `unit`, `currency`, `notes`, `as_of_date`, `component_scope`, etc.) use JSON `null` (or are omitted when optional).
- **Do NOT replace semantic enum `"none"` with `null`.** Where `"none"` is an explicit enum value (`claim_response`, `claim_certainty`, `statement_polarity`, `inspection_status`, `permit_status`), use `"none"` only when that semantic meaning applies.
- All dates must be valid calendar dates in `YYYY-MM-DD` format. Unknown dates stay `null`; never invent a date or copy PDF creation/modification dates into `document_date` unless the document itself states that date.

## 3. Source References & Extraction Method
- Every `evidence_record` must have at least one entry in `sources`.
- `sources[*].page` must be a 1-based integer within `1..file_manifest.page_count` and listed in `extraction_metadata.pages_reviewed`.
- `sources[*].document_id` and `sources[*].file_name` must match `document_metadata`.
- Always set `sources[*].extraction_method` explicitly:
  - `"text"` for ordinary PDF text-layer extraction
  - `"vector_checkbox"` for flattened form checkbox geometry
  - `"form_field"` for live AcroForm field values
  - `"ocr"` for OCR-derived text
  - `"visual_transcription"` for visual reading of scanned pages/images
  - `"unknown"` only if method cannot be determined

## 4. Semantic Guardrails (Layer 1 Fidelity)
- **Seller awareness vs existence:** A seller answering `"no"` to `"Are you aware of any roof leaks?"` has `claim_response: "no"`, `statement_polarity: "negates"`, `subject_existence: "not_addressed"` (it does NOT prove the roof has never leaked). Use `subject_existence: "reported_absent"` only when the question asks whether a feature exists (e.g., `"Does the property have solar panels? No"`).
- **Inspection coverage:** Set `inspection_status` from what the report states about examination of that subject. If the text states a disclaimer or obstruction (e.g., `"make no representation"`, `"not covered by this inspection"`, `"restrict the inspection"`, `"was not accessible"`), `inspection_status` MUST be `"partially_inspected"`, `"inaccessible"`, `"not_inspected"`, or `"not_tested"` — NEVER `"inspected"`.
- **Financial & work status:** Keep `quoted` vs `invoiced` vs `paid` distinct (`financial_status`), and `standalone`/`total` vs `line_item_of_total` distinct (`amount_scope`). Keep `recommended`/`quoted` vs `reported_completed`/`completion_documented` distinct (`work_status`).

## 5. Normalized Attributes (`ontology/attribute_ontology.yaml` — `0.2-draft`)
- Only emit `attribute_key` values defined in `ontology/attribute_ontology.yaml`.
- Prioritize **P0** comparable features and **P1** material property-specific facts; exclude **P2** boilerplate/administrative trivia.
- Match `value_type`, `unit`, and `allowed_values` (for `enum`) strictly:
  - `number` / `integer` must be JSON numbers, **never booleans or strings**.
  - `boolean` must be JSON `true`/`false`.
  - `date` must be `YYYY-MM-DD`.
  - `enum` must be one of `allowed_values`.
- `qualifier`: `"exact"`, `"approximate"`, `"reported"`, or `"unknown"`.
- `as_of_date`: the explicit date the attribute applies to (e.g., `document_date` or `inspection_date` for age/fee), or `null` if unknown.
- **Missing-value guardrail:** Never infer an attribute from silence, never equate missing evidence with `false` or `"none"`, never compute `*_age` from `*_installation_year`, never strip leading zeroes from `apn`, and never copy a folder name into `property_address` or `postal_code`.
- **Material risk preservation:** If a document states a material property-specific risk with no matching ontology key, keep it as an atomic `evidence_record` without forcing an unsupported attribute.
