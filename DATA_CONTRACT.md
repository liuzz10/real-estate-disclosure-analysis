# Canonical Data Contract (target; not yet implemented)

Preserve legacy v1.2 evidence semantics wherever compatible. Do not silently change the existing schema in place; create a versioned MVP schema and documented mapping after inspecting the original. JSON examples below are conceptual, not valid legacy schema instances.

## One JSON artifact, logically distinct sections
```json
{
  "schema_version": "mvp-draft",
  "document_metadata": {
    "document_id": "doc-local-001",
    "document_type": "home_inspection",
    "document_date": "2026-11-01",
    "page_count": 65
  },
  "evidence_records": [
    {
      "evidence_id": "ev-001",
      "category": "roof",
      "raw_source_text": "Approx. age: 22 yrs",
      "normalized_fact": "The roof is approximately 22 years old.",
      "reported_by": "inspector",
      "sources": [{"document_id": "doc-local-001", "page": 18}]
    }
  ],
  "normalized_attributes": [
    {
      "evidence_id": "ev-001",
      "attribute_key": "roof_age",
      "numeric_value": 22,
      "unit": "years",
      "qualifier": "approximate"
    }
  ]
}
```
The example is fictional. Actual required keys, enums, UUID mapping, nullability and schema versions must be decided in Milestone 1. Python attaches trusted byte hash, upload identity, processing versions and validation results; do not trust generated values for these.

## Metadata
File hash, name, size, page count, property ID, logical document ID, document type/title, reported date, inspection/signature date, issuer/author, report number if present, PDF creation/modification dates if present (not equivalent to report date), upload timestamp, processing status. Unknown stays unknown; never invent dates or addresses. Keep physical file versus logical document identity explicit if needed. File metadata matching is candidate generation only; exact SHA-256 is the initial dedup rule.

## Atomic evidence
One independently meaningful source assertion per record when possible; preserve qualifiers, attribution, polarity, temporality, uncertainty, component and location. Retain raw_source_text (verbatim when possible; distinguish OCR/visual transcription), normalized_fact (minimal contextualization), source file/page and other provenance available from legacy schema. Keep multiple source refs when appropriate. Do not turn seller lack of awareness into absence, inaccessible into inspected, prior leakage into current leakage, recommendation into completed repair, or quote into actual expense. Preserve evidence of explicit absence or non-inspection. Never infer undisclosed facts from silence. Source text is authoritative over generated paraphrase, but a source assertion itself is not necessarily true in the world.

## Semantic normalization
Map individual evidence to an approved, versioned YAML ontology. Typed values: numeric, text/enum, boolean, date; optional units, qualifiers, scope, location, as-of date. One evidence can yield zero or more attributes; every attribute must link to source evidence. Do not force unsupported mappings. Distinguish absent, unknown, unreported, false, not applicable, unverified. Null is not zero. Initial candidate keys: roof_age, roof_material, roof_installation_year, hvac_installation_year, electrical_panel_amperage, termite_section_1_cost, hoa_monthly_fee. Define semantics and units before accepting keys; quote vs actual cost must remain distinct. Attribute-level normalization is not cross-source resolution. Never overwrite competing source claims.

## Validation
- Structural: JSON Schema, required fields, types, enums, known ontology keys, IDs, referential integrity.
- Source fidelity: confirm excerpts/page and semantic entailment when possible; record method, reviewer/model, result and reason. Model confidence is not verification. Store source-verified, unverified and failed states separately; do not expose unverified claims as verified. Coverage is distinct from correctness; record unreadable pages and processing failures.
- Attribute checks: value matches evidence, allowed units/qualifiers, no inferred facts; independent validation state.
- Preserve rejected/unvalidated records in restricted staging or with explicit status and exclude from trusted retrieval/statistics by default; define final taxonomy during implementation.

## Embeddings
Generate locally from minimally contextualized evidence, using source type, subject/component and date when useful; avoid unnecessary PII. Store text, vector, model ID/version, dimension and source evidence ID. Embeddings do not replace evidence text. Query vectors must use compatible model and normalization. Re-embedding can use retained evidence without PDFs. Start by evaluating an English lightweight model (e.g. BAAI/bge-small-en-v1.5, 384 dimensions); multilingual retrieval and final model choice remain open.
