# MVP Implementation Plan

Implement in small increments. No public-facing product or paid API in Milestone 1. Preserve existing repository files. Test with synthetic or authorized/redacted fixtures.

## M1 — Extraction to canonical JSON
1. Inventory repo and original skills; inspect Stage 1 schema, taxonomy and validator. Record incompatibilities and proposed mapping before edits.
2. Create a new versioned extraction skill (suggest `.claude/skills/disclosure-extraction/`), schema, YAML attribute ontology and minimal sample fixtures. Keep legacy unchanged.
3. Remove cross-document derived outputs from new contract; preserve explicit source assertions, original excerpts and provenance. Separate metadata, evidence, normalized attributes.
4. Implement Python metadata/hash manifest and schema/reference/attribute validation; support source check status and errors. Provide CLI that prepares a local input and validates produced JSON; Claude Code is manually triggered, not a Python API call.
5. Add tests for dates, nulls, IDs, polarity, unverified records, unsupported attributes, missing pages, and duplicate hashes. Document workflow and limitations. Run one authorized/redacted PDF if available; otherwise mark real extraction untested.

Acceptance: repeatable human-triggered PDF → JSON workflow; valid synthetic sample; invalid sample rejected; evidence-to-attribute linkage verified; no cross-document inference, no API key, no raw PDF committed or auto-deleted. Record actual test results and any missing fixtures. Do not assert extraction accuracy without evidence. Before closing M1, pass the M1 independent evaluation gate defined in `evaluation/extraction/EVALUATION_SPEC.md` (and every future milestone M2–M4 must define its own evaluation gate when developed; see `evaluation/README.md`).

## M2 — Persistence and local embeddings
Create migrations after schema review, configure local or approved Supabase connection, implement transactional/idempotent import and authorization-scoped dedup. Generate embeddings locally, persist text/vector/model metadata, handle failures and resume safely. Test repeated import, invalid links, unauthorized cache reuse, vector compatibility and failure recovery. Acceptance: JSON → database → SQL and vector query, no paid model API required for pipeline.

## M3 — Retrieval and intelligence
Bounded tools: `query_attributes`, `search_evidence`, `get_evidence_source` (stored excerpt, not deleted PDF), `aggregate_region`, optional property comparison/conflict tools. Parameterized queries, access filters before retrieval, source references and explicit uncertainty. Define metric eligibility and cohort limits before regional aggregation. Evaluate extraction precision/recall on labeled samples, normalization accuracy, retrieval recall/precision, citation faithfulness, coverage and isolation. Establish numeric thresholds with owner after baseline measurement.

## M4 — Agent and application (later)
Test reasoning manually with Claude Code and bounded tools. Implement provider-neutral runtime and simple tool-calling agent only after retrieval works; Streamlit first if useful. Public deployment requires supported API credentials, authentication, privacy/retention policy, usage limits, cost tracking, monitoring and evaluation. SEO site/Next.js/FastAPI optional later. Legacy Stage 2/3 may be selectively adapted, not automatically enabled.

## Suggested repository layout (adapt to existing repo)
```text
AGENTS.md / CLAUDE.md / shared Markdown context
.claude/skills/disclosure-extraction/SKILL.md
schemas/  ontology/  src/  database/migrations/  tests/fixtures/
data/incoming/  data/extracted/  legacy/
.env.example  .gitignore  pyproject.toml (or requirements.txt)
```
Use ignore rules for PDFs, generated evidence, private fixtures, secrets, caches and local model files. Never overwrite the original archive or existing work without consent.
