# Milestone 1 test plan and suggested gates

Do not open real PDFs until owner approves one explicit file. Synthetic data only until then; do not recursively process data/incoming. Targets below are proposed, not results or claims of model quality.

## Deterministic tests (target: all pass)
| Case | Expected result |
|---|---|
| Synthetic example provided | Valid JSON Schema instance with FormatChecker |
| Missing required field, extra cross-document field, invalid calendar date | Reject |
| Wrong typed value, bool as number, unknown ontology key/unit/enum | Reject |
| Duplicate IDs, orphan attribute, unknown document ref, wrong filename | Reject |
| Page zero/out-of-range, reviewed/unreadable overlap, inconsistent completeness | Reject |
| Trusted manifest mismatches model output or source bytes | Reject / stop |
| Same bytes different filename | Same SHA-256; cache candidate only if authorized and compatible |
| Changed bytes same name/date, partial or failed prior extraction | No valid cache hit |
| Seller unaware vs actual absent; prior vs present leak; recommendation vs repair | Source assertions preserved; no inferred boolean or completion |
| Flattened checkbox or scanned page | Correct source method; uncertain visual reading unverified, never silently empty |
| Section I item vs total; invoice vs payment | No unsupported aggregate attribute |
| Unverified evidence | No false verified status; explicit review state |
| Bundle containing multiple reports | Stop/flag unsupported input |
| Sensitive paths | No Git tracking; no automatic sync or deletion |

Create tiny generated PDF fixtures for metadata/hash tests. Keep real files and all outputs in ignored local directories. Suggested local command after implementation: `python -m pytest -q`; capture exact actual command and results, not assumed passes.

## Real extraction evaluation (after approval)
Choose one readable inspection report, then one pest report (tables/amounts), then one SPQ/TDS (checkbox and negation) or scan if owner approves. Begin with just one report. Establish a human-reviewed reference list of materially important source assertions for a bounded page sample BEFORE inspecting model output to reduce bias. Audit both omissions and unsupported additions, page references, qualifiers, dates, and attributed speakers. For first pilot, 5–10 pages or all pages if short, with at least 20 atomic assertions if available; use exact denominator and record sample scope. Full selected PDF must be processed to claim complete coverage. A bounded test extraction must be marked partial if not all pages read.

Metrics: precision = correct extracted assertions / audited extracted assertions; recall = reference assertions recovered / labeled reference assertions; citation accuracy = correctly cited assertions / audited assertions; normalization accuracy = correct attribute mappings / audited proposed attributes (also measure recall over eligible labeled attributes separately). Count duplicates separately; do not let duplicates inflate recall. Zero denominator = not measured, not 100%. Unsupported factual additions and wrong negation/amount/source are reported explicitly, even if aggregate metrics look high.

Suggested first-pilot targets for owner review: 100% structural checks, 100% citation accuracy on audited sample, >=95% precision, >=90% recall, >=95% normalization precision, zero observed high-impact semantic reversals or fabricated facts. Small sample is only a debugging gate; not evidence of generalization. If an error is found, correct prompt/schema/validator and retest; report both before and after. No public release decision from a single PDF.

## Checks performed for this design package (not production implementation)
- Legacy `validate_evidence.py --self-test`: all 5 existing checks passed.
- Draft202012Validator.check_schema: passed.
- Provided synthetic JSON with FormatChecker: passed.
- Four draft structural negative cases (invalid date, boolean for numeric attribute, page zero, unexpected source_differences): rejected as expected.
- YAML ontology parsed during generation (13 proposed attribute keys). Cross-record, ontology and source checks still need implementation.
- No actual PDF contents read; no real extraction, local cache, Git, cloud, database or embedding tests executed.
