# Shared Progress Log

## 2026-12-11 — Baseline handoff
- Done: architecture discussions, scope decisions, selected legacy archive inspection, shared project context documents.
- Existing assets: original three legacy skills in `Archive.zip`; see LEGACY_REVIEW.md.
- Not done/verified: new skill, ontology, MVP schema, importer, local embeddings, migrations, live database, tests, real PDF benchmark, agent, UI. No coding changes to the legacy archive.
- Next: M1 in MVP_PLAN.md. Inspect actual local repository; determine source locations and environment, propose schema mapping, implement small tested extraction workflow.
- Blockers: local project path not provided here; no DB credentials or provisioning; no confirmed authorized PDF benchmark; final ontology and validation policy pending.

## 2026-12-11 — Shared agent instructions unified
- Owner-approved D16: AGENTS.md now includes the shared extraction guardrails previously in CLAUDE.md. CLAUDE.md imports AGENTS.md only.
- Updated README.md and DECISIONS.md. No architecture, schema, source code or database changes.
- Packaging checks: verified all ten context files, one-line CLAUDE.md and unchanged remaining design files. Actual agent loading and MVP runtime tests have not been performed.

## 2026-12-11 — Manual cross-device synchronization
- Owner-approved D17: unified AGENTS.md now defines explicit `sync push` and `sync pull` commands for Claude Code and Codex on separate computers. No automatic Git synchronization or commits.
- Updated README.md and DECISIONS.md; CLAUDE.md remains a single import of AGENTS.md. No architecture, schema, legacy code or MVP scope changes.
- Packaging validation: ten files retained; only AGENTS.md, README.md, DECISIONS.md and PROGRESS.md changed. No live GitHub repository, remote, push/pull or agent command execution tested.

## 2026-12-11 — Milestone 1 Steps 0–5 implemented (synthetic tests passing; pre-PDF gate)
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Milestone 1 Steps 0–5 (`MILESTONE_1_IMPLEMENTATION_PLAN.md`)
- Files inspected and changed:
  - Inspected: `AGENTS.md`, `CLAUDE.md`, `ARCHITECTURE.md`, `DATA_CONTRACT.md`, `DATABASE.md`, `DECISIONS.md`, `MVP_PLAN.md`, `LEGACY_REVIEW.md`, `PROGRESS.md`, `README.md`, `milestone-1-design/*`, `legacy/hatch-home-evidence-extractor/*`, `.gitignore`.
  - Created: `pyproject.toml`, `schemas/disclosure.v0.1.schema.json`, `ontology/attribute_ontology.yaml`, `src/__init__.py`, `src/ingestion.py`, `src/validation.py`, `src/cli.py`, `.claude/skills/disclosure-extraction/SKILL.md`, `.claude/skills/disclosure-extraction/references/extraction_rules.md`, `.claude/skills/disclosure-extraction/references/evidence_taxonomy.md`, `tests/__init__.py`, `tests/fixtures/synthetic_evidence.json`, `tests/test_ingestion.py`, `tests/test_validation.py`.
  - Preserved: all files in `legacy/` left untouched; `disclosures/` and `data/` untouched and ignored.
- Decisions proposed or owner-approved (IDs): Follows existing D01–D17 and `milestone-1-design/` draft (`mvp-0.1-draft` schema, `0.1-draft` ontology, single-logical-report M1 scope). No new decisions marked approved.
- Commands and actual test results:
  - `git check-ignore -v data/incoming/test.pdf data/extracted/run1/out.json .env .venv/ foo.pdf` -> all ignored by `.gitignore`.
  - `/opt/brew/bin/python3 legacy/hatch-home-evidence-extractor/scripts/validate_evidence.py --self-test` -> `SELF-TEST PASSED` (5/5).
  - `.venv/bin/python -m unittest discover -s tests -v` -> `Ran 15 tests in 0.066s — OK` (4 ingestion/cache tests with generated synthetic PDFs + 11 validation/ontology/semantic/sidecar tests).
  - `.venv/bin/python -m src.cli validate --json tests/fixtures/synthetic_evidence.json` -> `structural_status: "passed"`, `coverage_status: "complete"`, 0 errors, 0 warnings.
- Data/security considerations: No actual disclosure PDFs opened or processed; no secrets, paid APIs, database provisioning, embeddings, or Git commit/push performed.
- Known failures / blockers / limitations:
  - `pypi.org` egress was blocked in the agent sandbox, so `.venv` (Python 3.14.5) currently runs using the built-in stdlib fallbacks (`stdlib_fallback` for PDF metadata, YAML ontology parsing, and JSON Schema Draft 2020-12 checks). Install runtime dependencies locally with `.venv/bin/pip install -e ".[dev]"` (or `pypdf`, `jsonschema`, `PyYAML`, `pytest`) before real PDF testing so `pypdf` and `jsonschema.Draft202012Validator` are exercised.
  - Real PDF extraction (Step 6) has not been executed yet; waiting for owner review and explicit approval of one specific test PDF.
- Next concrete task: Owner reviews Steps 0–5 implementation, installs `.venv` dependencies locally if desired (`pip install -e ".[dev]"` and `pytest -q`), and approves one explicit single-report PDF for Milestone 1 Step 6 pilot extraction.

## 2026-12-11 — Fixed synthetic PDF fixture for pypdf; full pytest suite passes (15/15)
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Fix `make_synthetic_pdf()` fixture failure under `pypdf` in `tests/test_ingestion.py`
- Files inspected and changed:
  - Inspected: `tests/test_ingestion.py`
  - Changed: `tests/test_ingestion.py` (`make_synthetic_pdf()` replaced hand-written xref-less PDF bytes with `pypdf.PdfWriter`, preserving page count, `/CreationDate`, `/ModDate`, and `/Producer` marker variation). No production code in `src/` was modified.
- Decisions proposed or owner-approved (IDs): None.
- Commands and actual test results:
  - `.venv/bin/pytest -q` -> `15 passed in 0.35s` (4 `test_ingestion.py` tests using `pypdf.PdfReader` + 11 `test_validation.py` tests using `jsonschema.Draft202012Validator(FormatChecker())` and `PyYAML`).
  - `.venv/bin/python -m src.cli validate --json tests/fixtures/synthetic_evidence.json` -> `structural_status: "passed"`, `coverage_status: "complete"`, `schema_validator: "jsonschema"`, 0 errors, 0 warnings.
- Data/security considerations: Synthetic fixtures only; no real disclosure PDFs opened, no paid APIs, no Git synchronization.
- Known failures / blockers / limitations: None for synthetic Steps 0–5. Real PDF extraction (Step 6) remains unexecuted pending explicit owner approval of one test PDF.
- Next concrete task: Owner approves one explicit single-report PDF for Milestone 1 Step 6 pilot extraction.

## 2026-12-11 — Stage 0 configurable document classification and filtering implemented
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Add Stage 0 Document Classification & Filtering (`config/document_scope.yaml`, `src/document_scope.py`)
- Files inspected and changed:
  - Created: `config/document_scope.yaml`, `src/document_scope.py`, `tests/test_document_scope.py`
  - Updated: `src/ingestion.py` (extract `/Title`/`/Subject`/`/Author`/`/Creator` metadata without reading page text; classify in `prepare_run`; skip extraction/cache hit for `ignored` docs while preserving `file_manifest` and `document_classification`), `src/cli.py` (`finalize` refuses `ignored` documents with exit code 2), `ARCHITECTURE.md`, `milestone-1-design/MILESTONE_1_IMPLEMENTATION_PLAN.md`, `DECISIONS.md` (added `D18` as `Proposed`).
- Decisions proposed or owner-approved (IDs): `D18` (`Proposed` — pending owner confirmation).
- Commands and actual test results:
  - `.venv/bin/pytest -q` -> `21 passed in 0.82s` (15 existing ingestion/validation tests + 6 new `test_document_scope.py` tests covering priority supported types, supplemental reports, ignored docs, PDF metadata classification, ambiguous/mixed/unmatched `needs_review`, and `prepare`/`finalize` enforcement).
- Data/security considerations: Synthetic fixtures only; no real disclosure dataset processed; no paid APIs or Git synchronization performed.
- Known failures / blockers / limitations: Classification relies on filename and PDF Info metadata; documents with generic filenames and empty PDF metadata are intentionally routed to `needs_review` rather than silently ignored.
- Next concrete task: Owner reviews `config/document_scope.yaml` and `D18`, and approves one explicit single-report PDF for Milestone 1 Step 6 pilot extraction.

## 2026-12-11 — Refined document_scope.yaml, processing policies, and filename-only dry run across data/incoming/
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Refine Stage 0 `document_scope.yaml`, promote AVID to `core`, add processing policies, and run filename-only dry run across `data/incoming/`
- Files inspected and changed:
  - Updated: `config/document_scope.yaml` (`0.2-draft`: explicit `processing_policy` `core->extract`, `supplemental->metadata_only`, `ignored->skip`, `unknown->needs_review`; `avid` promoted to `core`; `specificity_overrides`; `bundle_review_patterns` separated so generic `"package"` does not override a reliable specific type), `src/document_scope.py` (`normalize_filename`, `normalize_text`, `processing_action`, `ambiguity_reason`, data-driven `specificity_overrides`), `tests/test_document_scope.py`.
  - Generated (ignored local artifact): `data/extracted/classification_inventory.csv` (verified ignored via `git check-ignore`).
- Decisions proposed or owner-approved (IDs): `D18` remains `Proposed` pending owner review.
- Commands and actual test results:
  - `.venv/bin/pytest -q` -> `24 passed in 1.14s` (9 tests in `test_document_scope.py`, 4 in `test_ingestion.py`, 11 in `test_validation.py`).
  - Filename-only dry run across `data/incoming/` (555 PDFs; no PDF opened/read/rendered/OCR'd): `extract` (`core`): 160, `metadata_only` (`supplemental`): 22, `skip` (`ignored`): 108, `needs_review` (`unknown`): 265 (257 unmatched + 8 ambiguous/bundle).
- Data/security considerations: Strictly filename-only `os.walk`; no PDF file contents opened, read, rendered, or extracted. `data/extracted/classification_inventory.csv` is Git-ignored and excluded from shared logs.
- Known failures / blockers / limitations: Unmatched `needs_review` items (257/555) reflect common California advisory variants (e.g. Square Foot & Lot Size Advisory, Water Conserving Plumbing Fixtures / WCMD, Wildfire Disaster Advisory, Lead-Based Paint, Megan's Law, Wire Fraud) and HOA Civil Code Sec. 4525/4530 naming patterns (`minutes of regular board meetings`, `financial statement review`, `prelim linked titlelook`) not yet listed in `config/document_scope.yaml`.
- Next concrete task: Owner reviews dry-run findings and refines `config/document_scope.yaml` / `DECISIONS.md` (`D18`) before approving a single PDF for Step 6 extraction.

## 2026-12-11 — Recorded D19 (Lead-Based Paint ignored) and generated complete unmatched/ambiguous review report
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Record `D19` in `DECISIONS.md` and produce complete review inventory of all 257 unmatched and 8 ambiguous files from `data/extracted/classification_inventory.csv`
- Files inspected and changed:
  - Inspected: `data/extracted/classification_inventory.csv`
  - Updated: `DECISIONS.md` (added `D19` as `Confirmed`), `PROGRESS.md`
  - Created (ignored local artifact): `data/extracted/unmatched_document_review.md` (verified ignored via `git check-ignore`)
  - Unchanged: `config/document_scope.yaml`, `src/document_scope.py`, and all `legacy/` files (no regex/classification logic modified pending owner approval).
- Decisions proposed or owner-approved (IDs): `D19` (`Confirmed` — standalone Lead-Based Paint documents classified as `ignored`; lead evidence inside supported reports still extracted).
- Commands and actual test results:
  - `git check-ignore -v data/extracted/unmatched_document_review.md` -> ignored by `.gitignore` (`data/extracted/`).
  - Deterministic inventory grouping over `data/extracted/classification_inventory.csv` -> 257 unmatched files grouped into 85 normalized groups (recommended: 155 `ignored`, 58 `core`, 29 `supplemental`, 15 `needs_review`; sum verified = 257) + all 8 ambiguous/bundle files documented.
- Data/security considerations: No PDF contents opened, read, rendered, or extracted; `unmatched_document_review.md` kept in Git-ignored `data/extracted/`.
- Known failures / blockers / limitations: None; waiting for owner approval of recommended classifications before updating `config/document_scope.yaml`.
- Next concrete task: Owner reviews `data/extracted/unmatched_document_review.md` and approves classification updates before implementation.

## 2026-12-11 — Recorded D20 (cross-property intelligence strategy) and created FEATURE_ONTOLOGY_PROPOSAL.md
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Record confirmed product strategy (`D20`) and propose expanded Property Feature Ontology + extraction strategy (`FEATURE_ONTOLOGY_PROPOSAL.md`)
- Files inspected and changed:
  - Inspected: `ontology/attribute_ontology.yaml`, `config/document_scope.yaml`, `DECISIONS.md`
  - Created: `FEATURE_ONTOLOGY_PROPOSAL.md` (P0/P1/P2 feature tiers, review of 13 existing keys, expanded ontology across 6 domains + property identity with all 10 required fields per feature, and intelligence-per-token document scope review)
  - Updated: `DECISIONS.md` (added `D20` as `Confirmed`), `PROGRESS.md`
  - Unchanged: `ontology/attribute_ontology.yaml`, `schemas/disclosure.v0.1.schema.json`, `config/document_scope.yaml`, and all `src/`/`legacy/` files.
- Decisions proposed or owner-approved (IDs): `D20` (`Confirmed` — cross-property comparison and aggregated property intelligence as primary competitive advantage; optimize for comparable intelligence per token).
- Commands and actual test results: Design/documentation task only; no code or schema changes executed.
- Data/security considerations: No real disclosure PDFs opened or processed; no Git synchronization performed.
- Known failures / blockers / limitations: Expanded ontology keys in `FEATURE_ONTOLOGY_PROPOSAL.md` are a proposal awaiting owner approval before updating `ontology/attribute_ontology.yaml`.
- Next concrete task: Owner reviews `FEATURE_ONTOLOGY_PROPOSAL.md` (including whether to target/demote high-token `ccrs`/`hoa_minutes`) and `unmatched_document_review.md` before updating `ontology/attribute_ontology.yaml` and `config/document_scope.yaml`.

## 2026-12-11 — Implemented Feature Ontology (0.2-draft), finalized MVP Document Scope (0.3-draft), and feature-driven Skill
- Date / agent: 2026-12-11 / Enchanté AI Assistant
- Task / milestone: Implement feature-driven extraction under D20 (`ontology/attribute_ontology.yaml` `0.2-draft`, `config/document_scope.yaml` `0.3-draft`, `.claude/skills/disclosure-extraction/`, validation & tests)
- Files inspected and changed:
  - Updated: `ontology/attribute_ontology.yaml` (`0.2-draft`: 47 attributes — 27 `P0`, 20 `P1`), `schemas/disclosure.v0.1.schema.json` (`ontology_version: "0.2-draft"`, added `esd` and `hoa_fee_disclosure` to `document_type`), `src/__init__.py`, `src/validation.py` (domain checks for new attributes), `config/document_scope.yaml` (`0.3-draft`: finalized `core` vs downgraded `supplemental` HOA/reports, D19 Lead-Based Paint `ignored`, `unmatched_document_review.md` refinements), `.claude/skills/disclosure-extraction/SKILL.md`, `.claude/skills/disclosure-extraction/references/extraction_rules.md`, `tests/fixtures/synthetic_evidence.json`, `tests/test_validation.py`, `tests/test_document_scope.py`, `DECISIONS.md` (`D18` confirmed, `D21` added as `Confirmed`), `PROGRESS.md`.
  - Updated (ignored local artifact): `data/extracted/classification_inventory.csv`.
  - Unchanged: all files in `legacy/`.
- Decisions proposed or owner-approved (IDs): `D18` (`Confirmed`), `D19` (`Confirmed`), `D20` (`Confirmed`), `D21` (`Confirmed`).
- Commands and actual test results:
  - `.venv/bin/pytest -q` -> `25 passed in 1.82s` (12 validation tests, 9 document scope tests, 4 ingestion tests).
  - Filename-only dry run across `data/incoming/` (555 PDFs; no PDF contents read): `extract` (`core`): 170 (30.63%), `metadata_only` (`supplemental`): 95 (17.12%), `skip` (`ignored`): 260 (46.85%), `needs_review` (`unknown`): 30 (5.41%: 22 unmatched + 8 ambiguous/bundle).
- Data/security considerations: Synthetic fixtures only for unit tests; filename-only `os.walk` for dry run; no real PDF contents opened/extracted, no paid APIs, no DB provisioning, no Git synchronization.
- Known failures / blockers / limitations:
  - Real PDF extraction (Step 6) has not been executed yet; waiting for explicit owner approval of one test PDF.
  - 30/555 files in `data/incoming/` remain `needs_review` (22 unmatched + 8 NHD/Prelim signature-page overlaps or generic disclosure bundles); this is intentional to avoid silent misrouting.
- Next concrete task: Owner approves one explicit single-report `core` PDF for Milestone 1 Step 6 pilot extraction.

## 2026-12-14 — Milestone 1 Step 6: Single-document real PDF pilot completed (pest_wdo, 8 pages)
- Date / agent: 2026-12-14 / Enchanté AI Assistant
- Task / milestone: Milestone 1 Step 6 single-document real PDF pilot (`pest_wdo`, 8 pages)
- Files inspected and changed:
  - Inspected (single authorized pilot PDF only): 1 `pest_wdo` report (8 pages) via `pypdf` text extraction + rendered PNGs of pages 1 and 7 (`PDFKit`) for flattened checkbox/DocuSign visual reading.
  - Generated (ignored under `data/extracted/`): `manifest.json`, `draft.json`, `extraction.json`, `validation_sidecar.json`, `evaluation_report.md`, `pages/page_1.png`, `pages/page_7.png`.
  - Updated: `PROGRESS.md`. No changes to `src/`, `ontology/`, `schemas/`, `config/`, or `legacy/`.
- Decisions proposed or owner-approved (IDs): None new; executed under confirmed `D18`–`D21`.
- Commands and actual test results:
  - `python -m src.cli prepare` -> `supported` (`pest_wdo`, `core -> extract`), `page_count: 8`, `cache_lookup: no_match`.
  - `python -m src.cli finalize` -> first run caught semantic contradiction (`EV-004` `reported_absent` + `inspected`); after fixing `EV-004` to `not_addressed`, second run passed (`structural_status: "passed"`, `coverage_status: "complete"`, `schema_validator: "jsonschema"`, `0` errors, `1` expected warning on `EV-001` `property_identity`).
  - Extraction metrics: `15` atomic `evidence_records`, `8` `normalized_attributes` (`5` P0, `3` P1), `15/15` page citations verified by model source review; human review in `validation_sidecar.json` remains `unverified`.
- Data/security considerations: Exactly one real PDF processed; original PDF preserved untouched; all outputs kept in Git-ignored `data/extracted/`; no addresses/excerpts logged in `PROGRESS.md`.
- Known failures / blockers / limitations:
  - Token usage not exposed by Enchanté runtime.
  - Page 1 checkboxes and Page 7 DocuSign amount/signature were absent from the text layer and required visual page rendering (`PDFKit`) — confirming that text-only extraction is insufficient for DocuSign/flattened WDO forms.
- Next concrete task: Owner reviews pilot `extraction.json` and `evaluation_report.md`, and decides whether to proceed to additional pilot document types (`home_inspection`, `tds`/`spq`, `nhd`) or Milestone 2 persistence.

## 2026-12-14 — Milestone 1 Extraction Evaluation Design completed (`evaluation/extraction/`)
- Date / agent: 2026-12-14 / Enchanté AI Assistant
- Task / milestone: Design Milestone 1 Extraction Evaluation module (`evaluation/README.md`, `evaluation/extraction/*`) and record project-wide per-milestone evaluation principle (`D22` Proposed)
- Files inspected and changed:
  - Created: `evaluation/README.md`, `evaluation/extraction/EVALUATION_SPEC.md`, `evaluation/extraction/ANNOTATION_GUIDELINES.md`, `evaluation/extraction/judge_prompt.md`, `evaluation/extraction/rubric.yaml` (`0.1-draft`), `evaluation/extraction/evaluation_result.schema.json` (`0.1-draft`).
  - Updated: `DECISIONS.md` (added `D22` as `Proposed`), `MVP_PLAN.md`, `ARCHITECTURE.md`, `PROGRESS.md`.
  - Unchanged: `src/`, `ontology/`, `schemas/`, `config/`, `.claude/skills/`, and `legacy/`.
- Decisions proposed or owner-approved (IDs): `D22` (`Proposed` — per-milestone evaluation gate principle + M1 hybrid evaluation design, 10-doc `dev`/`held_out` benchmark, and acceptance thresholds).
- Commands and actual test results:
  - `.venv/bin/python` `Draft202012Validator.check_schema` on `evaluation/extraction/evaluation_result.schema.json` + `yaml.safe_load` on `evaluation/extraction/rubric.yaml` -> `Schema and rubric valid!`.
  - No real PDFs processed; no evaluation code implemented yet (design & specification only).
- Data/security considerations: Real benchmark PDFs, human annotations, and evaluation outputs must remain in Git-ignored `data/evaluation/` or `data/extracted/`; external judge sharing requires explicit owner authorization.
- Known failures / blockers / limitations: Acceptance thresholds, benchmark sample selection, and `D22` require owner review and approval before implementing `src/eval_*` modules.
- Next concrete task: Owner reviews `evaluation/extraction/EVALUATION_SPEC.md`, `rubric.yaml`, `judge_prompt.md`, `ANNOTATION_GUIDELINES.md`, and `D22`, then approves implementation of the M1 evaluation tooling and benchmark annotation.

## 2026-12-14 — Milestone 1 Evaluation Module implemented & tested (D22 Confirmed)
- Date / agent: 2026-12-14 / Enchanté AI Assistant
- Task / milestone: Implement Milestone 1 Evaluation Module (`src/eval_prep.py`, `src/eval_deterministic.py`, `src/eval_import.py`, `tests/test_evaluation.py`) under confirmed `D22`
- Files inspected and changed:
  - Created: `src/eval_prep.py`, `src/eval_deterministic.py`, `src/eval_import.py`, `tests/test_evaluation.py`.
  - Updated: `DECISIONS.md` (`D22` -> `Confirmed` with `evidence_recall >= 0.95` & explicit denominators), `evaluation/extraction/rubric.yaml`, `evaluation/extraction/EVALUATION_SPEC.md`, `evaluation/extraction/evaluation_result.schema.json` (added `denominators`), `evaluation/extraction/judge_prompt.md`, `src/cli.py` (added `eval-prepare`, `eval-deterministic`, `eval-import`), `.gitignore` (added `data/evaluation/`), `PROGRESS.md`.
  - Unchanged: `.claude/skills/disclosure-extraction/`, `ontology/attribute_ontology.yaml`, `schemas/disclosure.v0.1.schema.json`, and all `legacy/` files.
- Decisions proposed or owner-approved (IDs): `D22` (`Confirmed`).
- Commands and actual test results:
  - `git check-ignore -v data/evaluation/pilot/test.json` -> ignored by `.gitignore` (`data/evaluation/`).
  - `.venv/bin/pytest -q` -> `28 passed in 2.10s` (12 validation tests, 9 document scope tests, 4 ingestion tests, 3 evaluation module tests).
- Data/security considerations: Synthetic fixtures only; no additional real PDFs processed; no automatic external AI submissions; no paid APIs; no Git synchronization.
- Known failures / blockers / limitations:
  - External LLM judge evaluation of the Termite Report pilot requires manual execution by the owner (or authorized external LLM session) and import via `eval-import`.
  - Benchmark (`5 dev / 5 held_out`) remains unexecuted until owner authorizes sample selection and blind annotation.
- Next concrete task: Owner manually evaluates the existing Termite Report pilot using `eval-prepare`, `eval-deterministic`, an external LLM with `judge_prompt.md`, and `eval-import` (commands provided in handoff report).

## Update template (append after each meaningful task)
```text
Date / agent:
Task / milestone:
Files inspected and changed:
Decisions proposed or owner-approved (IDs):
Commands and actual test results:
Data/security considerations:
Known failures / blockers:
Next concrete task:
```
Never mark a task completed unless verified. Separate observed behavior, assumptions, and recommendations. Do not record secrets, actual addresses, private PDF contents or customer identifiers in shared context.
