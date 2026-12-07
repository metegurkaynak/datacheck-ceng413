# AI usage log

## 2026-12-06 — Planning

- Tool: ChatGPT.
- Task: Read the CENG413 briefing, compare possible domains, distinguish the Okan showcase example from the term project, and prepare the Turkish/English project plan.
- Scope decision: Requirements, sprints, and test tracking remain the core; CSV checks are limited to required fields, uniqueness, finite numbers, and inclusive ranges.
- Mistake and correction: Early suggestions placed unnecessary emphasis on matching the Okan demo's university topic. The team clarified that the presentation supplies the product requirements and the demo is a technical example.

## 2026-12-07 — First implementation baseline

- Tool: ChatGPT / Codex Work Mode.
- Task: Generate the Django models, CSV engine, forms, services, English interface, snapshots, demo fixtures, tests, Docker/CI templates, and setup documentation.
- Checks actually performed are recorded in `docs/VERIFICATION.md`.
- Concrete mistake and correction: The initial static storage configuration required a collected manifest while running page-render tests. It caused template rendering errors. Development storage was separated from production manifest storage, and the Docker build was explicitly configured to generate the production manifest. The affected rendering tests were rerun.
- Student review status: Pending. Mete and Bilal must review their owned modules, explain the main workflow, record their actual edits, and rerun the checks. AI generation is not a substitute for the briefing's code-explanation requirement.

Append real tasks, changes, errors, and verification outcomes as development continues. Do not invent student contributions or claim a deployment that has not happened.
