# Team responsibilities

The initial code baseline was generated with AI assistance. Ownership below means responsibility for reviewing, understanding, testing, and maintaining the module; it does not claim either student has already authored or reviewed every line.

| Area | Mete Gürkaynak | Bilal Can Uğur |
| --- | --- | --- |
| Project/epic and requirements | Primary owner | Review |
| Sprint planning | Primary owner | Board integration |
| CSV parsing and four checks | Primary owner | Execution integration |
| Test definitions, ordering, copies | Relationship support | Primary owner |
| Run review, QA recording, history | CSV engine support | Primary owner |
| Status aggregation and board | Review rules | Primary owner |
| Docker, database, VibeHub setup | Primary owner | Joint verification |
| CI and dependency security check | Deployment support | Primary owner |
| Tests and documentation | Own modules | Own modules |

## First review

1. Together: read `models.py`, trace Project → Epic → Requirement → TestCase → TestStep → StepResult, and explain the separate Sprint relationship.
2. Mete: explain `parse_csv` and `evaluate_check` using both sample files; make and test one small change in an owned module.
3. Bilal: explain draft vs saved runs, version invalidation, failure precedence, and `finalize_run`; make and test one small change in an owned module.
4. Together: perform the README demo, run the automated tests, and inspect `AI_USAGE_LOG.md`.
5. After review: use separate Git branches for later work and review changes before merging.

## Demo roles

- Mete: PM (project, epic, sprint), then BA (requirement and measurable criterion).
- Bilal: QA (test steps, invalid CSV, saved failure, corrected CSV, history).
- Both: code questions, CI, Docker, and deployment explanation.

The briefing's feature ranges divide as Mete FR-01–08 and FR-14–17; Bilal FR-09–13 and FR-18–24. Count equality is not a guarantee of equal effort. Rebalance actual work after each working session.
