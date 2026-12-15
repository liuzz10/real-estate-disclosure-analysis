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
| D18 | Confirmed (refined by D21) | Add configurable Stage 0 document classification and filtering via `config/document_scope.yaml` and `src/document_scope.py` using normalized filenames, PDF metadata, and deterministic rules. |
| D19 | Confirmed | All standalone Lead-Based Paint documents (including property-specific Lead-Based Paint disclosures, advisories, booklets, and acknowledgments) are classified as `ignored` (`skip`; do not extract contents). Lead-related evidence found within supported documents (e.g., Home Inspection Reports, TDS, SPQ) is still extracted normally. |
| D20 | Confirmed | Product & extraction strategy: the primary long-term competitive advantage is cross-property comparison and aggregated property intelligence rather than comprehensive disclosure summarization. Optimize for useful, comparable property intelligence per token while preserving material property-specific risks and source-grounded evidence. |
| D21 | Confirmed | Finalized MVP Stage 0 scope (`config/document_scope.yaml` `0.3-draft`) and expanded Feature Ontology (`ontology/attribute_ontology.yaml` `0.2-draft`, 47 P0/P1 attributes). Default extraction (`core`) is limited to Home Inspection, Termite/WDO, TDS, SPQ, ESD, NHD, AVID, Preliminary Title, HOA Budget/Financials, HOA Reserve Study, HOA Fee/Special Assessment Disclosures, and HOA Litigation. General HOA docs, HOA Minutes, CC&Rs, HOA Insurance, and supplemental property reports default to `supplemental` (`metadata_only`). Ambiguous/mixed/unmatched PDFs stay `needs_review`. |
| D22 | Confirmed | Project-wide per-milestone evaluation gate & M1 Extraction Evaluation (`evaluation/README.md`, `evaluation/extraction/`): every milestone must define its own evaluation strategy, measurable acceptance criteria, and acceptance gate when developed. M1 evaluation combines deterministic checks, model-agnostic external LLM-as-a-Judge (`reference_based` and `reference_free` modes via `judge_prompt.md`, `rubric.yaml`, `evaluation_result.schema.json`), and human review, with a 10-document (`5 dev / 5 held_out`) benchmark and confirmed acceptance thresholds: 100% schema compliance & source attribution, >=95% evidence precision, evidence recall (important in-scope facts), P0 precision/recall, and normalization accuracy, 0 critical/unsupported errors, explicit denominators, and `null` on zero denominators. |

## Superseded ideas
- Stage 1A + Stage 1B as mandatory ingestion: replaced by extraction-only scope plus normalization enrichment.
- Store complete OCR/document-level representation: explicitly rejected.
- Separate LLM normalization call by default: replaced by combined task, with independently replaceable data.
- Early Claude API purchase and dedicated OCR service: deferred.

## Open decisions
Final ontology/schema and validation statuses; handling large/compound PDFs; exact cache-version key; source-check methods and acceptance metrics; local embedding model and dimension; local vs hosted database for first integration; retention duration and authorization policy; aggregate eligibility and privacy threshold; public runtime/provider and pricing. Record owner approval and rationale when resolved.
