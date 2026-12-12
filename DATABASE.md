# Database Design (proposed)

Target: Supabase PostgreSQL + pgvector; use JSONB for rich/less frequently queried fields. Local PostgreSQL with pgvector is acceptable for tests. Start with SQL migrations and psycopg; no ORM required initially. Do not provision a live project or run migrations without explicit owner authorization.

## Tables
| Table | Key / relationships | Main fields |
|---|---|---|
| properties | property_id UUID PK | normalized address, city, state, ZIP, county, APN where known |
| documents | document_id UUID PK; property_id FK | SHA-256, file name/size/page count, type, report/inspection/signature dates, issuer, report number, optional fingerprint, metadata JSONB |
| disclosure_packages | package_id UUID PK; property_id FK | owner/tenant scope, created_at |
| package_documents | package_id + document_id | package membership, uploaded filename/time if needed |
| document_access | document_id + principal | authorization scope for document and derived data |
| processing_runs | run_id UUID PK; document_id FK | provider, model, skill/schema/ontology versions, status, timestamps, counts, cost when available |
| evidence | evidence_id UUID PK; document_id/run_id FK | source-local ID, category/subcategory, raw_source_text, normalized_fact, source refs, reported_by, semantic fields JSONB, validation status |
| normalized_attributes | attribute_id UUID PK; evidence_id FK | key, numeric/text/boolean/date value, unit, qualifier, ontology version, validation status |
| evidence_embeddings | embedding_id UUID PK; evidence_id FK | contextualized_text, vector, model ID/version, input hash, created_at |

The table list is a target, not a demand to create all tables immediately. For bundled PDFs, add a physical-file/logical-document mapping if needed. Use database UUIDs distinct from model-local IDs. Establish stable ID mapping per run. Retain source references; do not flatten multi-page provenance into one page number. Use SQL NULL for unknown values; map legacy `none` only according to field meaning. Typed attributes need constraints to prevent multiple incompatible value columns and invalid keys/units.

## Integrity, access and indexing
- Foreign keys, unique constraints, idempotent imports; atomic transactions or explicit resumable states for embedding jobs.
- Index hash plus authorization scope and extraction-version compatibility; avoid a global uniqueness rule that leaks another tenant's data or existence. Cache reuse must never grant unauthorized document/evidence access.
- B-tree indexes for property/ZIP, document, evidence category, attribute key, run status. Start with exact vector search, evaluate ANN/HNSW only as volume warrants. Dimension/model choice must precede vector migration; separate incompatible vector spaces.
- Least-privilege DB role; parameterized SQL; server-only credentials in local `.env`, `.env.example` placeholders, never Git or chats. Use SSL for hosted database. Before external beta, enforce and test tenant isolation in retrieval, writes, caches and aggregates; configure RLS where applicable and do not expose service role keys.
- Retention/deletion covers extracted data, embeddings, logs, caches and backups as applicable. No raw PDF blob or full OCR storage. Treat excerpts as potentially sensitive.

## Aggregation (later)
Never directly average evidence rows. Define property-level eligibility and conflict resolution per metric, dedup reports/properties, consider as-of dates and comparable scopes, report count/denominator/missingness and suppress small or unauthorized cohorts. Keep derived aggregates separate from source claims. Example: roof age is reported at document date; normalize to a common date only if defensible, otherwise report as recorded.

## Setup
Owner creates Supabase project only if choosing cloud. Free tier is a starting option, not a guaranteed capacity or price; verify current plan. Add connection string locally, run versioned migrations after approval. No credentials or cloud project are included. Before using real data, confirm authorization, privacy policy and security configuration.
