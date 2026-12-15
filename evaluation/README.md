# Evaluation Principles & Milestone Roadmap

This directory defines the evaluation framework for **Real Estate Disclosure Analysis**.

## Project-Wide Evaluation Principles

1. **Mandatory Per-Milestone Gate:** Every milestone must define its own evaluation strategy, measurable acceptance criteria, and acceptance gate before it is considered complete. Future milestone evaluations (M2, M3, M4) will be designed when their respective components are developed—not upfront.
2. **Independence of Evaluator & Extractor:** Self-assessment by the extraction model is never treated as independent verification. Distinguish strictly between:
   - **Deterministic validation** (schema, types, units, references, manifest/hash integrity, numerical consistency)
   - **Independent LLM-as-a-Judge** (model-agnostic semantic grading via portable prompts and rubrics)
   - **Human review** (ground-truth annotation, critical-fact audit, judge calibration, final acceptance)
3. **Strategy Alignment (D20):** Evaluate not only factual accuracy, but also **comparable property intelligence per token**—rewarding high-value `P0`/`P1` extraction and penalizing hallucination, duplication, and `P2` boilerplate bloat.
4. **No Fabricated Metrics:** Unavailable telemetry (e.g., runtime token counts, latency, or zero-denominator rates) must be recorded as `null` / `not_measured`, never estimated or set to `100%`.
5. **Privacy & Data Boundaries:** Keep all real PDFs, human annotations on real properties, and property-specific evaluation outputs in Git-ignored local directories (`data/evaluation/` or `data/extracted/`). Only share source documents with external LLM judges when explicitly authorized.

## Milestone Evaluation Roadmap

| Milestone | Scope | Evaluation Module | Status |
|---|---|---|---|
| **M1 — Extraction & Semantic Normalization** | Stage 0 classification/manifest + Stage 1 atomic evidence & `0.2-draft` attribute extraction | `evaluation/extraction/` | **Designed (this specification)**; awaiting owner approval & implementation |
| **M2 — Persistence & Local Embeddings** | PostgreSQL/pgvector schema, idempotent import, tenant-scoped dedup, local embedding compatibility | `evaluation/persistence/` *(deferred)* | Not designed; design when M2 is developed |
| **M3 — Retrieval & Intelligence** | Parameterized SQL/vector retrieval, citation faithfulness, cohort aggregation eligibility | `evaluation/retrieval/` *(deferred)* | Not designed; design when M3 is developed |
| **M4 — Agent & Application** | End-to-end bounded tool reasoning, refusal/uncertainty behavior, UI accuracy | `evaluation/agent/` *(deferred)* | Not designed; design when M4 is developed |
