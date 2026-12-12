# Legacy Source Inventory

Source: user-provided `Archive.zip`, inspected in this ChatGPT session. Inventory and selected skill/schema contents verified; no full code audit or runtime test performed. Retain original files unmodified. This bundle contains context only, not a copy of the archive.

## Stage 1: hatch-home-evidence-extractor
- `SKILL.md`: package-level extraction; asks “What do the documents say?”; requires `property_evidence.json` and HTML report.
- `schemas/property_evidence.schema.json`: schema_version const `1.2`; top-level keys `schema_version`, `property`, `documents`, `evidence_records`, `evidence_relationships`, `repair_events`, `quoted_amounts`, `source_differences`, `missing_information`, `hoa`, `system_components`, `extraction_metadata`.
- `references/evidence_taxonomy.md`, `scripts/validate_evidence.py`, `scripts/render_report.py`, `tools/extract_form_checkboxes.py`, `tools/backfill_semantic_fields.py` exist.
- Evidence definition includes `raw_source_text`, `normalized_fact`, `category`, `subcategory`, `location`, `component`, `statement_type`, `reported_by`, `claim_response`, `claim_certainty`, `statement_polarity`, `subject_existence`, `inspection_status`, `value`, `unit`, `amount`, `currency`, `sources`, `extraction_confidence`, `verification_status` (not required), and additional fields. `source_ref` includes `document_id`, `file_name`, `page`, optional extraction method/mark geometry. Document definition includes dates, source organization, author, page count, OCR required, quality and completeness.
- Reuse taxonomy, atomic semantics and relevant validator logic. New scope requires a versioned contract without mandatory package-derived relationships, inferred missing information or report rendering. Do not merely omit required legacy keys and call output v1.2. Preserve direct repair/amount/component statements as source evidence. Check checkbox handling and OCR fidelity against real samples before relying on model-only extraction.

## Stage 2: hatch-home-property-analysis (deferred)
- `SKILL.md`: asks what evidence indicates; forbids recommendations, scores, contradiction resolution and legal/offer advice. Declares input schema 1.1.
- `references/analysis_taxonomy.md`, `scripts/analysis_model.py`, `scripts/validate_analysis.py`, `scripts/render_analysis_report.py`, `tests/fixtures/property_evidence.json` exist. Potential future reuse after compatibility and tests.

## Stage 3: hatch-home-buyer-guidance (deferred)
- `SKILL.md`: inputs Layer 1 schema 1.1 and Layer 2 schema 2.0; separates recorded condition from disclosure completeness; future cohort percentile ranking; does not estimate repair costs or give legal/offer advice.
- `scripts/extract_metrics.py`, `scripts/guidance_model.py`, `scripts/render_guidance_report.py` exist.

## Known migration issue
Stage 1 schema is 1.2 while Stage 2/3 instructions specify 1.1. Actual runtime compatibility is not established. Verify validators and fixtures rather than assuming compatibility. Prior conversation examples are illustrative, not an exact schema contract. Remove macOS metadata/bytecode from new source control, but retain original archive intact.
