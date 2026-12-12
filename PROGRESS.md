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
