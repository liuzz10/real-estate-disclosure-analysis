# Real Estate Disclosure Analysis — Shared Project Context

Baseline: 2026-12-11. This is the handoff for human developers, Codex, Claude Code and other AI assistants. It is a specification, not an implemented MVP. Product owner: Joy. Product working name: Real Estate Disclosure Analysis (Hatch).

## Quick start
1. Copy these Markdown files into the root of the existing local project; merge any existing project rules into AGENTS.md before replacing CLAUDE.md with its single import. AGENTS.md is the shared instruction source; CLAUDE.md contains only `@AGENTS.md`.
2. Place the original `Archive.zip` or its extracted three skill directories in `legacy/` (or tell the agent their actual location). This context bundle does not duplicate the original source archive.
3. Open the project folder in Codex or Claude Code. Ask it to read AGENTS.md (or CLAUDE.md), ARCHITECTURE.md, DATA_CONTRACT.md, DATABASE.md, DECISIONS.md, MVP_PLAN.md, LEGACY_REVIEW.md and PROGRESS.md before editing.
4. Begin Milestone 1 only. Review the proposed changes and tests before expanding scope.

`DECISIONS.md` is the decision log; `PROGRESS.md` is the shared work log. `ARCHITECTURE.md` and `DATA_CONTRACT.md` define the current target, while `DATABASE.md` gives the provisional physical design. Keep these in Git, without private property data, credentials, or raw disclosures. AI assistants do not automatically share chat history; these files are the portable source of project context. Review AI updates before treating them as decisions.

## First instruction to either coding agent
> Read the shared project context and inspect the existing repository and legacy skills. Start Milestone 1 in MVP_PLAN.md. Preserve legacy code, identify any schema incompatibilities, propose a concise implementation plan, then implement and test the smallest approved extraction-to-JSON workflow. Do not provision cloud resources, use paid APIs, or delete source PDFs. Update PROGRESS.md with actual changes, commands, test results and blockers.

## Switching computers (manual sync)
Use the same private GitHub repository on the Claude Code computer and the Codex computer. Before switching away, tell the current agent `sync push`; after opening the repository on the other computer, tell its agent `sync pull`. These are natural-language commands defined in AGENTS.md. Normal development never automatically commits or synchronizes. Local environment variables, private inputs and AI chat history are not synchronized by Git.
