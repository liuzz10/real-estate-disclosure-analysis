# Milestone 1 — Extraction & Semantic Normalization Evaluation Specification

Status: **Confirmed (`D22`)** (`evaluation_version: 0.1-draft`, `rubric_version: 0.1-draft`).  
Scope: **Milestone 1 only** (Stage 0 classification/manifest + Stage 1 atomic evidence extraction & `0.2-draft` attribute normalization). Does not design M2/M3/M4 evaluations.

---

## 1. Three-Tier Hybrid Evaluation Architecture

1. **Deterministic Evaluation (Python, zero LLM cost):**
   - Validates JSON strictness, `schemas/disclosure.v0.1.schema.json` (Draft 2020-12 + `FormatChecker`), `ontology/attribute_ontology.yaml` (`0.2-draft`) key/type/unit/enum/domain bounds, `file_manifest` SHA-256/byte/page consistency, `pages_reviewed` / `unreadable_pages` disjointness & completeness, ID uniqueness, referential integrity, and semantic consistency guardrails (`src/validation.py`).
   - Checks Stage 0 `document_classification`, `processing_action`, and SHA-256 deduplication behavior.
   - Checks numerical consistency between linked `normalized_attributes` and `evidence_records` (`amount` / `value`) without overwriting competing claims.
2. **Independent LLM-as-a-Judge (Model-Agnostic, Manual External Handoff):**
   - Evaluator is strictly independent of the extractor (supports Claude, GPT, Gemini, or other LLMs via `judge_prompt.md` and `rubric.yaml`).
   - Supports **manual external evaluation and local JSON import** conforming to `evaluation_result.schema.json`—no paid API integration required.
   - Supports two modes:
     - **`reference_based`**: compares `extraction.json` against human-verified ground truth (`gold_reference.json`) created prior to viewing extractor output.
     - **`reference_free`**: evaluates original PDF pages + `extraction.json` directly against `ontology/attribute_ontology.yaml`, `config/document_scope.yaml`, and `rubric.yaml`.
3. **Human Review (Calibration & Final Acceptance):**
   - Authorizes and creates blind ground-truth annotations (`ANNOTATION_GUIDELINES.md`).
   - Audits all critical facts (`P0` values, dollar totals, hazard zones, seller negations), disputed judge findings, and representative samples.
   - Calibrates LLM judge agreement against human labels before trusting `reference_free` scoring at scale.
   - Strictly distinguishes `extractor self-assessment` vs `llm_judge` vs `human_verified` (`verification_tier`).

---

## 2. Evaluation Scope & Metrics

### Dimensions Evaluated
- **Stage 0:** Document classification (`core` / `supplemental` / `ignored` / `needs_review`), `file_manifest` integrity, SHA-256 deduplication, and `pages_reviewed` coverage.
- **Evidence Fidelity:** Atomic evidence correctness, completeness, grounding in cited physical pages, source attribution (`reported_by`), `statement_polarity`, `claim_certainty`, `subject_existence`, `inspection_status`, dates, units, and qualifiers.
- **Feature Intelligence (D20):** `P0` feature precision & recall, `P1` material risk/fact coverage, normalization accuracy (`attribute_key`, `value`, `unit`, `qualifier`, `as_of_date`, `component_scope`), hallucination, duplication, and `P2` boilerplate filtering.
- **Efficiency (when runtime telemetry is available):** Processing latency (`latency_seconds`), `input_tokens`, `output_tokens`, `cost_usd`, and `cost_per_correct_p0_usd` (recorded as `null` when unavailable—never fabricated).

### Metric Definitions
- `evidence_precision` = `correct_extracted_evidence / total_audited_extracted_evidence`
- `evidence_recall` = `matched_reference_evidence / total_reference_evidence` *(reference-based only; duplicates counted once)*
- `source_attribution_accuracy` = `records_with_exact_page_and_speaker / total_audited_evidence`
- `p0_feature_precision` = `correct_extracted_p0_attributes / total_extracted_p0_attributes`
- `p0_feature_recall` = `matched_reference_p0_attributes / total_reference_p0_attributes`
- `p1_material_fact_coverage` = `matched_reference_p1_facts / total_reference_p1_facts`
- `normalization_accuracy` = `correctly_normalized_attributes / total_extracted_attributes`
- Zero denominator is recorded as `null` (`not_measured`), never `1.0`.

---

## 3. Error Taxonomy & Issue Separation

See `rubric.yaml` for machine-readable codes. Findings must separate:
1. **Extractor / Normalization Errors (`E_*`):**
   - Critical: `E_HALLUCINATION`, `E_POLARITY_REVERSAL`, `E_EPISTEMIC_INFLATION`, `E_INFERRED_MISSING`
   - Major: `E_WRONG_CITATION`, `E_OMISSION_P0`, `E_NORMALIZATION_ERROR`
   - Minor: `E_OMISSION_P1`, `E_DUPLICATION`, `E_LOW_VALUE_BLOAT`
2. **Ontology Gaps (`G_ONTOLOGY_GAP`):** Material property-specific risk lacks an ontology key; **not** penalized if preserved in `evidence_records`.
3. **Source Readability Limitations (`S_SOURCE_UNREADABLE`):** Damaged scan, illegible handwriting, or missing pages; recorded separately from extractor accuracy.
4. **Evaluation Uncertainty (`U_EVAL_UNCERTAINTY`):** Ambiguous source wording where neither judge nor annotator can assign truth with certainty.

---

## 4. Representative Benchmark & Dev/Held-Out Split

Propose a small **10-document** benchmark across `core` document types (no batch extraction until approved):

| Split | Size | Composition (Single-Report PDFs) | Purpose |
|---|---:|---|---|
| **Development (`dev`)** | 5 docs | 1 `home_inspection`, 1 `pest_wdo` (with flattened checkboxes/DocuSign), 1 `tds` or `spq` (checkbox/negation), 1 `nhd`, 1 `hoa_budget` or `preliminary_title` | Prompt/skill/validator debugging & judge calibration |
| **Held-Out (`held_out`)** | 5 docs | 1 `home_inspection`, 1 `pest_wdo`, 1 `tds`/`spq`, 1 `nhd`, 1 `preliminary_title` or `hoa_reserve_study` (from unseen properties) | Unbiased M1 acceptance gate measurement |

- **Privacy rule:** Keep all real benchmark PDFs, human reference annotations, and per-property evaluation JSONs in Git-ignored `data/evaluation/` or `data/extracted/`. Only share documents with external LLM judges when explicitly authorized by the owner.

---

## 5. Confirmed M1 Acceptance Criteria (`D22`)

| Gate Metric | Confirmed Target |
|---|---|
| Structural & schema compliance (`schemas/disclosure.v0.1.schema.json`) | **100%** |
| Source page & speaker attribution accuracy | **100%** |
| Evidence precision | **>= 95%** |
| Evidence recall (important in-scope facts) | **>= 95%** |
| `P0` feature precision | **>= 95%** |
| `P0` feature recall | **>= 95%** |
| Normalization accuracy (`value`, `unit`, `qualifier`, `as_of_date`) | **>= 95%** |
| Critical factual errors (`E_HALLUCINATION`, `E_POLARITY_REVERSAL`, `E_EPISTEMIC_INFLATION`, `E_INFERRED_MISSING`) | **0** |
| Unsupported claims | **0** |

---

## 6. Lightweight Implementation Plan (Next Phase, Pending Approval)

1. **Evaluation Package Preparation (`src/eval_prep.py` / CLI `eval-prepare`):** Package one authorized `extraction.json`, `manifest.json`, `rubric.yaml`, `judge_prompt.md`, and optional `gold_reference.json` into a self-contained local bundle under `data/evaluation/`.
2. **Deterministic Scorer (`src/eval_deterministic.py`):** Compute deterministic metrics, check `ontology_version`/`schema_version`/`rubric_version` alignment, and emit a base `evaluation_result.json` (`verification_tier: "deterministic"`).
3. **External LLM Judge Handoff & Importer (`src/eval_import.py`):** Validate imported judge JSON against `evaluation_result.schema.json`, verify `source_sha256` and `rubric_version`, and store without overwriting human reviews.
4. **Human Review & Calibration CLI:** Merge human adjudication into `verification_tier: "human_verified"` and compute judge-vs-human agreement on the `dev` split before running `held_out`.
5. **Regression Tests (`tests/test_evaluation.py`):** Synthetic tests for deterministic scoring, schema rejection of malformed judge outputs, zero-denominator `null` handling, and version mismatch rejection.
