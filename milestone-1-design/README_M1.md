# Install this Milestone 1 design package

Place the entire `milestone-1-design/` folder at the repository root alongside AGENTS.md, legacy/ and data/. This is a supplemental design draft, not a replacement for Project Context V3. Keep all seven other design files in the folder. Do not overwrite existing schema, skill, README, AGENTS.md, PROGRESS.md or legacy files with these drafts. SYNTHETIC_EXAMPLE.json is fictional and safe as a test fixture, not a real extraction or data import.

Recommended prompt to Claude Code:

Read AGENTS.md, the existing shared project context, and all files in milestone-1-design/. Treat MILESTONE_1_IMPLEMENTATION_PLAN.md as the proposed M1 plan and CANONICAL_SCHEMA_PROPOSAL.json / attribute_ontology.yaml as draft inputs. Inspect actual legacy code and local repository for inconsistencies. Do not read any PDF contents or process batches. Before coding, report any blocking discrepancies; otherwise implement approved steps 0–5, using only synthetic fixtures. Preserve legacy. Keep the schema and ontology in single authoritative runtime locations, update PROGRESS.md with actual test results and any proposed changes. Stop before step 6 and request approval for one specific test PDF. No paid API, database provisioning, automatic deletion, Git fetch/pull/commit/push, or deferred features.

Use the prompt only after reviewing/approving the design; if not approved, ask for review only. This package cannot inspect your Mac's latest changes. It includes no production skill or validator yet. No Git action was performed. Keep real PDFs and extracted data local and ignored.
