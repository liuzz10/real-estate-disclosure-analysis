# Decision Log

Baseline 2026-12-11. Status distinguishes owner-confirmed direction from implementation proposals. Do not reinterpret a proposal as owner approval.

| ID | Status | Decision / rationale |
|---|---|---|
| D01 | Confirmed | Buyer-facing disclosure product; start with MVP, develop reusable evidence database for future comparisons and regional analytics. |
| D02 | Confirmed | Use only the former Stage 1 extraction capability now. Preserve legacy Stage 2/3; no automatic execution. |
| D03 | Confirmed | Remove proposed Stage 1B from ingestion. Relationship/conflict/missing-information inference belongs to later intelligence. |
| D04 | Confirmed | Store selected atomic source-grounded facts, minimal semantic transformation; no full digital document representation or persistent raw PDFs. |
| D05 | Confirmed | Retain PDF identification metadata and fingerprints for future duplicate matching (dates, names and other metadata useful but not decisive). |
| D06 | Agreed MVP direction | SHA-256 exact dedup initially; fuzzy matching, page diff and sophisticated versions deferred. |
| D07 | Confirmed | Use existing Claude Code subscription for manually triggered initial extraction instead of buying API tokens. JSON is provider-neutral handoff. |
| D08 | Confirmed | Combine extraction and semantic normalization in one AI task while preserving separate JSON sections and evidence links (logical separation, execution fusion). |
| D09 | Agreed MVP direction | Store structured fields and evidence text, plus local embeddings; do not replace text with vectors. |
| D10 | Proposed / accepted planning baseline | One Supabase PostgreSQL + pgvector with JSONB; no separate vector/graph DB. Physical schema and cloud choice not yet executed. |
| D11 | Proposed | Python, SQL migrations, psycopg, JSON Schema/Pydantic, YAML ontology, sentence-transformers, pytest; choose final versions after environment inspection. |
| D12 | Agreed scope | Initial work is data pipeline, then retrieval, then agent/UI. Local Streamlit later; public SEO site and paid runtime deferred. |
| D13 | Required guardrail | Source fidelity validation separate from schema validation; source status distinct from source truth. Authorized data access and safe dedup; no public inference using personal subscription credentials. |
| D14 | Proposed | One JSON per input PDF; bundled logical-document handling, global IDs and exact schema migration pending. |
| D15 | Proposed | Temporary PDF retention until checks/import; no automatic deletion without explicit authorization. |

| D16 | Confirmed | One shared AGENTS.md for all agents; CLAUDE.md imports AGENTS.md only. Detailed task-specific procedures belong in SKILL.md. |

| D17 | Confirmed | Cross-device Git synchronization is manual and explicitly owner-triggered: `sync push` before switching computers and `sync pull` on the other computer. No automatic commit, fetch, pull or push during ordinary development. Shared private Git repository; safe fast-forward-only pulls and no force pushes. |

## Superseded ideas
- Stage 1A + Stage 1B as mandatory ingestion: replaced by extraction-only scope plus normalization enrichment.
- Store complete OCR/document-level representation: explicitly rejected.
- Separate LLM normalization call by default: replaced by combined task, with independently replaceable data.
- Early Claude API purchase and dedicated OCR service: deferred.

## Open decisions
Final ontology/schema and validation statuses; handling large/compound PDFs; exact cache-version key; source-check methods and acceptance metrics; local embedding model and dimension; local vs hosted database for first integration; retention duration and authorization policy; aggregate eligibility and privacy threshold; public runtime/provider and pricing. Record owner approval and rationale when resolved.
