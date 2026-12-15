# Architecture

## Product goal
Build a buyer-facing California residential real-estate disclosure analysis product. The long-term differentiator is an evidence-grounded property intelligence database that supports property questions, comparison and regional statistics, not simply PDF summarization. Start with an internal, manually triggered MVP; later consider a public B2C website, organic discovery/SEO and monetization. Do not assume authorization to reuse documents across users or for commercial statistics.

## Current pipeline
```mermaid
flowchart TD
  A[Temporary local PDF] --> B[Python: identity, hash, metadata, dedup]
  B --> C{Authorized valid cache hit?}
  C -->|Yes| H[Reuse existing extraction]
  C -->|No| D[Claude Code: Extraction Skill]
  D --> E[Canonical JSON: metadata, evidence, attributes]
  E --> F[Schema, source and attribute checks]
  F --> G[Persist evidence and attributes]
  F --> I[Local contextualized evidence embedding]
  G --> J[(PostgreSQL + pgvector)]
  I --> J
  H --> J
  J --> K[Structured SQL and semantic retrieval]
  K --> L[Later: Agent, analysis and regional aggregation]
```

### Stage 0 — Ingestion, Classification, and Filtering
Python computes SHA-256 from original bytes, file name, size, page count and available PDF metadata, tracks package membership and property identity. Exact hash matching only in MVP. Reuse only if access is authorized and extraction versions/completion are compatible. A new hash is a new document candidate; dates and names are not proof of equality. No complex version management or fuzzy matching yet.

Stage 0 also runs deterministic document classification and scope filtering using `config/document_scope.yaml` (filenames, PDF Info metadata, and deterministic rules — no LLM calls or full PDF text extraction). Documents are classified as:
- `supported`: MVP priority reports (Home Inspection, Termite/WDO, TDS, SPQ, NHD, Preliminary Title, relevant HOA documents) and property-specific supplemental reports with material inspection findings, repair estimates, or repair completion evidence. Eligible for Stage 1 extraction.
- `ignored`: generic statutory advisories (`local_state_advisory`), routine transaction/agency forms (`transaction_document`), or marketing flyers (`mls`). Preserve `file_manifest` and classification status in `manifest.json` only; skip full PDF extraction.
- `needs_review`: ambiguous, unmatched, or mixed/bundle PDFs (e.g., matching multiple distinct supported types, both supported and ignored rules, or bundle keywords). Never silently ignore; hold for owner review.

### Stage 1 — Disclosure Extraction Skill
One human-triggered Claude Code task produces one canonical JSON artifact per input PDF/document unit. Logical tasks: (1) document metadata and atomic evidence extraction; (2) semantic normalization of eligible evidence into typed attributes; (3) contextualized evidence text when needed. These can be executed together, not necessarily one underlying model call. Keep the outputs separate and linked by evidence IDs. For compound PDFs, keep original file/page identity and logical document boundaries; detailed splitting policy is open. No cross-document comparison, conflict resolution, inferred missing information, risk scoring or recommendations. A recommendation explicitly stated by the source is evidence, not AI advice.

### Deterministic Python pipeline & M1 Evaluation Gate
Validate JSON/schema, types, references and ontology; check provenance and source fidelity while the PDF is accessible. Persist validation state (not just schema validity). Use stable IDs and idempotent transactions. Store original excerpts and minimally contextualized evidence; create local embeddings from contextualized evidence text. Normalized data and embeddings are derived, independently replaceable representations. No second LLM call required for the intended initial workflow; optional source verification or correction may require human/model review. Independent Milestone 1 evaluation (deterministic + model-agnostic LLM-as-a-Judge + human review) is specified in `evaluation/extraction/EVALUATION_SPEC.md`; every future milestone defines its own evaluation gate when developed (`evaluation/README.md`).

### Storage
One Supabase-hosted PostgreSQL database with JSONB and pgvector (proposed implementation). Local development may use PostgreSQL + pgvector instead. No persistent raw PDFs, full OCR text, or complete document representation. Store document identifiers/fingerprints, metadata, evidence excerpts, canonical attributes, vectors and processing records. Keep temporary local files until validation and successful persistence; deletion must be explicitly authorized and follow retention policy. Hashes cannot recover PDFs. Evidence extraction is intentionally lossy; omitted facts and visual context may require re-upload. Source citations after PDF deletion reference retained excerpts/page metadata, not independently accessible original pages.

### Intelligence (later, outside ingestion)
SQL retrieval, semantic search, regional aggregation, optional conflict/relationship detection, evidence resolution, and property comparison. Agent may use bounded read-only tools; no unrestricted SQL. Stage 2/3 legacy analysis and guidance are not part of current extraction scope; reuse later if justified. Regional aggregation requires comparable observations, per-property dedup, date/as-of logic, conflict policy, eligibility, denominator, sample counts and authorized cohort access. Never represent uploaded samples as the entire market.

### Application (later)
Local Streamlit prototype, core logic independent of UI. Consider FastAPI/Next.js for public deployment. Claude API or approved runtime provider only when needed; preserve JSON interface. No personal subscription credentials as a public inference backend. Verify provider terms and data permissions before real client or commercial processing.

## Boundaries and non-goals
No Google OCR integration, separate vector DB, graph DB, complex orchestration, microservices, automated public upload, paid LLM API, or exhaustive precomputed evidence graph in initial MVP. Avoid premature optimization. No actual cloud project, credentials, tables, or working pipeline are asserted by this specification.
