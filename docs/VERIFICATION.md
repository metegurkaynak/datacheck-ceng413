# Verification record — version 0.1.0

Date: **7 December 2026**. These results distinguish executed checks from generated configuration.

## Executed successfully

| Check | Result |
| --- | --- |
| Django system check | No issues reported |
| Automated code suite | 32 tests passed |
| Clean runtime installation | The pinned runtime requirements installed in a separate virtual environment |
| Suite in the clean runtime environment | The same 32 tests passed without the development tooling installed |
| Dependency vulnerability audit | 10 pinned runtime distributions audited; no known vulnerabilities reported at execution time |
| Static collection | Production manifest and compressed assets generated |
| Native Gunicorn HTTP smoke | Homepage, upload, QA review, save, board JSON, and run detail returned expected results |
| Invalid CSV | Price steps returned Passed / Failed; project counts: 2 verified, 1 failed |
| Corrected CSV | Price steps returned Passed / Passed; project counts: 3 verified, 0 failed |
| History preservation | Both saved runs remained readable |
| Process restart | A restarted Gunicorn process read the same local SQLite results |
| Hashed CSS | Collected hashed CSS served over HTTP with status 200 |
| Production-mode template rendering | Rendering with DEBUG=False used the collected manifest successfully; this was a controlled test using the local development database configuration |
| Database readiness | `/readyz` returned 200 with the local database; the automated test verifies a sanitized 503 on a connection failure |
| JavaScript syntax | `node --check static/core/app.js` passed |
| Shell syntax | `sh -n docker-entrypoint.sh start-local.sh` passed |
| Configuration syntax | Compose, GitHub workflow, and the three Kubernetes YAML documents parsed successfully |

Machine-readable results are included in `dependency_audit.json` and `http_smoke_result.json`.

## Not executed in this environment

- **Docker image build and container runtime:** the Docker CLI/daemon is not available. The Dockerfile, Compose file, and CI smoke job are prepared, not certified by a local container run.
- **PostgreSQL runtime/migrations/persistence:** no PostgreSQL server was available. The adapter and production configuration are supplied; database behavior was executed with local SQLite. Repeat the tests against PostgreSQL and verify app-restart persistence before final deployment.
- **VibeHub build/deployment:** no connected project or deployment credentials were supplied. No production URL has been created and no VibeHub build logs have been reviewed.
- **GitHub-hosted workflow:** the YAML is supplied but has not run in an external repository.
- **Visual/browser interaction:** Playwright's required browser was not installed; the system Chromium launcher pointed to a missing executable, and the official browser download was denied by the environment. HTTP workflow, template rendering, and JavaScript syntax were checked, but visual layout and automatic browser polling were not verified in a running browser.
- **Windows launcher:** CRLF formatting is supplied, but the `.bat` file was not executed on Windows in this Linux environment.
- **Student review:** Mete and Bilal still need to inspect, explain, and maintain the generated baseline.

## Repeat before the course demo

1. Start locally on Windows and complete the README workflow in a real browser, including the second-tab sprint board update.
2. Build/run Compose with PostgreSQL; verify UID 10001, health/readiness, read-only root behavior, resource limits, and persistence.
3. Run the pipeline in the selected source repository.
4. Configure and deploy the app on VibeHub with DEBUG=0, PostgreSQL, the real hostname, and private environment values.
5. Record the actual deployment URL and results here. Do not mark unexecuted checks as passed.
