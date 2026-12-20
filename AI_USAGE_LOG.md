# AI usage log

## 2026-12-06 to 2026-12-07 - Planning and implementation

ChatGPT and Codex assisted with interpreting the course brief, drafting the Django models, views, CSV checks, test suite, interface, Docker configuration, CI workflow and setup guides. The project uses CSV deliveries to demonstrate the link between requirements, tests and sprint status.

## 2026-12-15 - Improvements and Final Verification

### AI Tool
ChatGPT

### Purpose
- Reviewing the project against course requirements.
- Generating additional automated tests.

### Changes and Improvements
- Allowed manual-only tests to run without a CSV file.
- Disabled the Gunicorn control socket to avoid permission errors.
- Improved interface consistency and readability.

### Quality Assurance
AI-generated code is subject to the same automated tests,
dependency security checks, and CI pipeline as other code.

## 2026-12-16 - Deployment and verification

- Tool and task. ChatGPT assisted with interpreting VibeHub image scans and startup logs. Codex reviewed the GitHub source archive and prepared documentation updates.
- Changes. The Docker build applies Debian updates and removes unused packaging tools after dependency installation. Django includes the pod's resolved local addresses in its allowed hosts when running in Kubernetes.
- Mistake and correction. The initial AI-assisted configuration overlooked the host used by Kubernetes health probes. Gunicorn listened on port 8080, but repeated GET /healthz requests returned HTTP 400. The host configuration was adjusted in commit 424a7ae. The deployed application subsequently served the demo.
- Verification. The team ran three invalid and three corrected CSV deliveries and recorded one manual review. The source archive passed 37 automated tests.

## 2026-12-20 - Archive and QA updates

ChatGPT and Codex helped implement archive and restore, draft cancellation, evidence attachments and regression tests. We simplified the earlier approach by dropping the submission receipt table and report export. A browser form guard handles repeat clicks. The existing QA finalization lock remains. Django caught an overlong database value for cancelled drafts. The stored value was shortened to VOID while the user-facing label remains Cancelled. See docs/VERIFICATION.md for the local checks.

Codex also aligned Cancel links and added a per-step Remove file control for unsaved evidence. Django and simulated DOM tests covered navigation and file selection.

## 2026-12-20 - Deletion and Recovery

Codex assisted with implementing soft deletion, a 15-day
recovery period, permanent deletion with confirmation,
stable requirement numbering and automated cleanup.
Additional tests covered data recovery and related records.
See [verification](docs/VERIFICATION.md) for the results.