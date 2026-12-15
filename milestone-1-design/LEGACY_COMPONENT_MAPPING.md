# Legacy component mapping — Archive.zip review

Source inspected: uploaded Archive.zip (three directories); relevant Stage 1 SKILL.md, taxonomy, JSON Schema v1.2, validator function definitions and semantic checks; Stage 2/3 SKILL.md headings and input version declarations. This is not a full line-by-line audit of all renderers and analysis scripts. Original code remains untouched.

| Source | Action | Reason / mapping |
|---|---|---|
| hatch-home-evidence-extractor/SKILL.md | Refactor in new skill | Keep Layer 1 boundary, scan/checkbox handling, atomicity, attribution and QA; change package inventory to single selected file. Remove mandatory HTML, relationships, source differences and inferred missing-document checks. |
| references/evidence_taxonomy.md | Adapt selected sections | Retain Atomic Evidence, Statement Types, Subject Categories, subcategory guidance, Location/Component, Claim Response/Certainty, Source Classifications/Item Numbers, Inspection/Recommendation, Negative Evidence, Attribution, Extraction Confidence. Use repair/cost distinctions only as source-level facts. Do not carry relationship/difference/missing-info generation instructions into runtime. |
| schemas/property_evidence.schema.json | New version derived | Actual 12 top-level fields; copy category enum (e.g. `roof_attic`, `wdo_pest`, not invented `roof` or `termite` categories), source_ref geometry, statement types and semantic enums. Use new schema, never overwrite v1.2. |
| scripts/validate_evidence.py | Adapt useful checks | `validate_semantic_fields`, `_stated_limit_phrase`, ID uniqueness and source-link ideas. Existing validator expects package-level structures, IDs and string `none` conventions; not drop-in compatible. Do not pass new JSON to it unchanged. |
| tools/extract_form_checkboxes.py | Retain optional helper | Flattened form mark geometry, requires pdfplumber. Not equivalent to OCR and does not solve scanned image-only pages. |
| tools/backfill_semantic_fields.py | Defer | Legacy 1.1→1.2 migration, not needed for new extraction. |
| scripts/render_report.py | Defer | Legacy mandatory HTML is not M1 requirement. |
| hatch-home-property-analysis (all files) | Preserve/defer | Stage 2 consumes package evidence; SKILL.md names schema 1.1. Compatibility with new schema not asserted. Synthetic fixture may be adapted only after checking privacy; do not assume existing fixture is synthetic. |
| hatch-home-buyer-guidance (all files) | Preserve/defer | Stage 3 names schema 1.1, uses metrics/scoring and cohort ranking. No execution in M1. |

## Top-level mapping
| Legacy field | New proposal |
|---|---|
| schema_version | new `mvp-0.1-draft`; not compatible with old consumers |
| property | owner-supplied grouping ID in manifest; source property facts as `property_identity` evidence, optional normalized attributes; no inferred master property record |
| documents | one `document_metadata` object + trusted physical `file_manifest` |
| evidence_records | preserve atomic records, key semantic fields and source references; optional permit/date/amount detail retained |
| evidence_relationships | omitted; downstream intelligence |
| repair_events | explicit work/repair facts in evidence; work_status optional, no inferred grouping |
| quoted_amounts | explicit monetary evidence with currency, financial_status, amount_scope, item_number; no aggregation or parent link inference |
| source_differences | omitted; downstream intelligence |
| missing_information | omitted as derived package analysis; explicit source statements about absent/unreadable/uninspected facts remain evidence; processing coverage in extraction_metadata |
| hoa | HOA assertions remain evidence; supported recurring fee attribute only |
| system_components | equipment assertions remain evidence; component/location fields retained; no consolidated component summary |
| extraction_metadata | coverage and version record, distinct from external review status |

## Compatibility issues and choices
- SKILL.md asks for `ocr_status`, actual document schema specifies `ocr_required`. Draft retains nullable ocr_required and explicit per-source extraction method; coverage is separate. Do not label visually read scan empty.
- Legacy required fields and string `none` are intentionally relaxed for optional details; retain semantic enum values such as `claim_response: none`, `inspection_status: none` where they express domain meaning. Missing optional numeric/date/text values use null or omission per schema. Avoid blanket substitution inside raw excerpts.
- Source_ref legacy permits page `none`; new draft requires physical page integer. If unavailable, flag issue and do not publish a fabricated citation.
- Legacy `status` and `verification_status` free text removed from model output to prevent self-certification; separate review record. Legacy `extraction_confidence` retained as model estimate, not verification.
- Legacy amount parent/child and repair relationship functionality is deferred; `amount_scope` and `financial_status` preserve explicit source labels. No automatic totals or pooling of line items.
- Legacy property value arrays could represent competing facts; new evidence stores each assertion separately with citations rather than selecting one.
- Legacy semantic self-test was actually executed: `python hatch-home-evidence-extractor/scripts/validate_evidence.py --self-test` passed all five built-in guard checks. This is not a full pipeline, schema migration or extraction accuracy test.
