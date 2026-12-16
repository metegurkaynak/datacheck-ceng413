# AI usage log

## 2026-12-06 to 2026-12-07 — Planning and implementation

ChatGPT and Codex assisted with interpreting the course brief, drafting the Django models, views, CSV checks, test suite, interface, Docker configuration, CI workflow and setup guides. The project uses CSV deliveries to demonstrate the link between requirements, tests and sprint status.

## 2026-12-15 — Improvements and Final Verification

### AI Tool
ChatGPT

### Purpose
- Reviewing the project against course requirements.
- Generating additional automated tests.

### Changes and Improvements
- Updated the Windows launcher for Python version compatibility.
- Allowed manual-only tests to run without a CSV file.
- Preserved CSV requirements for automated tests.
- Restricted numeric validation to ASCII digits.
- Updated requirement numbering to start from REQ-001 per project.
- Disabled the Gunicorn control socket to avoid permission errors.
- Improved interface consistency and readability.

### Quality Assurance
AI-generated code is subject to the same automated tests,
dependency security checks, and CI pipeline as other code.

## 2026-12-16 — Deployment and verification

- Tool and task. ChatGPT assisted with interpreting VibeHub image scans and startup logs. Codex reviewed the GitHub source archive and prepared documentation updates.
- Changes. The Docker build applies Debian updates and removes unused packaging tools after dependency installation. Django includes the pod's resolved local addresses in its allowed hosts when running in Kubernetes.
- Mistake and correction. The initial AI-assisted configuration overlooked the host used by Kubernetes health probes. Gunicorn listened on port 8080, but repeated GET /healthz requests returned HTTP 400. The host configuration was adjusted in commit 424a7ae. The deployed application subsequently served the demo.
- Verification. The team ran three invalid and three corrected CSV deliveries and recorded one manual review. The source archive passed 37 automated tests. See [verification](docs/VERIFICATION.md) for the evidence and scope.
