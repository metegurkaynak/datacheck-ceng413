# Briefing coverage

Source: the supplied `TermProject.pptx`. It summarizes 24 features in five ranges; individual FR texts were not supplied. The rows below map those groups rather than inventing individual FR definitions.

| Briefing group | Implementation | Verification |
| --- | --- | --- |
| FR-01-04: project and epic | Create/edit/delete/restore projects and epics; epic priority | Web forms; trash recovery test |
| FR-05-08: requirements | Create/edit, acceptance criteria, text/epic/status filters, linked tests | Project and requirement pages; scoped forms |
| FR-09-13: test cases | Requirement link, edit, ordered steps, up/down reordering, independent copy | Copy and reordering tests; test detail page |
| FR-14-17: sprint | Create/edit, selected requirements add/remove, dates, planned/active/completed | Scoped membership validation; sprint board |
| FR-18-24: execution/live status | CSV observations, manual step results, QA explanations, derived statuses, three-second board updates, immutable saved history | End-to-end HTTP workflow; truth tables; history/version tests |

## Core logic

Failure wins over pending results. A requirement is Verified only when it has linked tests and every current test has a saved passing run for its current definition. Empty tests/requirements are never implicitly successful. Planning state is separate from test status.

## Engineering rules

| Rule | Supplied implementation |
| --- | --- |
| Stateless deployment and VibeHub database | PostgreSQL required in production; draft and final results in database; no uploaded-file archive |
| Non-root, pinned image | Dockerfile uses UID/GID 10001 and a fixed Python tag |
| Environment configuration | Production key/database/hosts supplied through environment; generated local credentials excluded |
| Health and resources | `/healthz`, `/readyz`, Compose resource limits, Kubernetes template with requests/limits |
| Tests and security pipeline | Django tests and pip-audit; GitHub workflow plus Docker smoke job |
| README and AI log | README, startup guide, deployment notes, actual assistance log |

## Optional features deliberately deferred

Login/project permissions and AI-generated suggestions. A manual QA step is supported, but there is no role-based access claim. The Okan demo is a technical reference; its university theme, chat page, Go language, and email page are not used as additional term project requirements.

## Delivery example semantics

The tracked requirements describe a CSV delivery's acceptance contract. For example, prices must be numeric and non-negative. A negative input correctly produces a Failed delivery result. DataCheck's own unit tests verify that this rejection is implemented correctly and should themselves pass.

## Extensions

Delete and restore within 15 days are available for projects, epics, requirements, test cases and sprints. Drafts can be cancelled and restored. QA reviewers can attach evidence with the shared key. A submit guard reduces accidental repeat clicks.
