# DataCheck

CSV data quality and requirements, sprint, and test tracking for CENG413 - Software Quality Standards.

**Team:** Mete Gürkaynak (230212058) and Bilal Can Uğur (230212003).  
**[Live application](https://ceng413-230212058.okan-uni.atptech.services/)** · [GitHub Actions](https://github.com/metegurkaynak/datacheck-ceng413/actions) · [Verification](docs/VERIFICATION.md)  
**Interface and project documentation:** English. See `QUICKSTART.md` for Windows setup.

## What the application does

Create projects and epics, write measurable requirements, plan sprints, define ordered test steps, and review CSV data deliveries. Four optional automated step types check required fields, uniqueness, finite numbers, and inclusive numeric ranges. Manual steps are also supported.

Automated observations and QA decisions are stored separately. QA reviews and saves a run; saved results determine the test and requirement statuses. The sprint board refreshes every three seconds while visible. A corrected file creates a new run rather than overwriting history.

An invalid CSV failing its acceptance criteria is different from a bug in DataCheck. The automated code tests verify that the CSV checker and tracking logic work correctly.

## Local start on Windows

Install Python 3.12 or 3.13, extract the package, and double-click `start-local.bat`. Keep the terminal open and visit:

<http://127.0.0.1:8000/>

The launcher creates a virtual environment, installs pinned runtime dependencies, initializes a local SQLite database, and adds synthetic demo data if it does not exist. It explicitly selects local development mode rather than using any inherited production database configuration. Use Ctrl+C to stop it. It does not reset existing demo data.

Manual PowerShell commands, without virtual-environment activation:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:DJANGO_DEBUG = "1"
Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000 --noreload
```

A temporary development signing key is generated if none is supplied. Production mode requires a real environment-supplied `DJANGO_SECRET_KEY` and PostgreSQL `DATABASE_URL`.

## Local start on Linux or macOS

With Python 3.12 installed:

```sh
sh start-local.sh
```

The local launchers use SQLite only for development. Persistent deployment data belongs in PostgreSQL on VibeHub.

## Live demo

Use synthetic data only. The public demo has no per-user access controls. Open **Product Data Migration → Sprint 1 - Data Quality Validation**. Select **Required Product Fields** to compare the CSV test and the manual review. In **Run history**, compare runs #1 and #2 to see the original price error and the corrected delivery. The board reflects current results and may change after further runs.

A test with only manual steps can run without a file. Inspect the data separately, record the QA decision and explain the evidence. The automated observation remains **Not run**. History displays **(manual run)** with zero uploaded rows. Any automated step requires a CSV.

## Local demo with seed data

1. Open **Product Data Migration**. Synthetic seed data starts with two verified requirements and one failed price requirement.
2. Open **Sprints & board → Sprint 1 - Basic data acceptance** in another tab.
3. Open **Test cases → Prices are numeric and non-negative → Run CSV check**.
4. Upload `samples/invalid_products.csv`. Numeric values pass; the non-negative price step fails.
5. Review the observations and save the QA results. The requirement and board show Failed.
6. Run `samples/valid_products.csv` and save the results. Both price steps pass and the requirement becomes Verified.
7. Open **Run history** and show both saved runs. Try changing a test step: the current definition then requires a new run, while earlier snapshots remain unchanged.

All synthetic seed runs are labeled as demo data. You may instead create a new project from an empty workspace. `seed_demo` does not modify an existing project named Product Data Migration.

## Status rules

- Any failed step makes its test Failed.
- At least one step, all Passed: test Passed.
- Otherwise: test Not run.
- Any failed linked test makes the requirement Failed, even if another test has not run.
- At least one linked test, all Passed: requirement Verified.
- Otherwise: requirement Waiting for tests.
- Only saved runs for the current definition determine current test status. Drafts do not verify a requirement.
- Sprint management state is independent of test status.

Changes to a test definition, its steps, or its requirement invalidate its current result. Saved runs retain their original step descriptions, rules, observations, and QA decisions. Completed runs cannot be edited through the application.

## CSV contract

- UTF-8, optionally with a BOM; comma delimiter; non-empty, unique column headers.
- At least one data row; up to 1 MiB and 5,000 data rows. Blank physical lines are skipped.
- Surrounding whitespace is trimmed. Identifiers are compared case-sensitively.
- A uniqueness check ignores empty cells; use a required-field step to check them. Duplicate counts count occurrences after the first.
- Numbers use ASCII digits and a period as the decimal separator. Currency text, thousands separators, NaN, and infinity fail numeric checks. Scientific notation is accepted if finite.
- Range bounds are inclusive; at least one bound is required. Non-numeric values also fail a numeric-range check.
- A missing target column fails that step with a clear explanation.
- Error counts include all failing rows; at most 20 examples per step are retained. Reported line numbers refer to physical CSV lines, including the header.
- The uploaded source file is processed, not archived. History stores its name, SHA-256 digest, row count, and bounded observations.
- A different QA decision requires an explanation, and never replaces the recorded automated observation.

## Tests and security check

PowerShell, after local setup:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
$env:DJANGO_DEBUG = "1"
.\.venv\Scripts\python.exe manage.py collectstatic --noinput
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test --verbosity 2
.\.venv\Scripts\pip-audit.exe --disable-pip --no-deps -r requirements.txt
```

Linux/macOS use `.venv/bin/python` and `.venv/bin/pip-audit` with the same arguments and `export DJANGO_DEBUG=1`.

The test suite covers CSV boundaries, non-finite numbers, failure precedence, empty records, immutable history, definition changes, independent copies, reordering, cross-project form validation, CSRF, HTML escaping, readiness failures, and an HTTP-level upload/review/board workflow.

`pip-audit` checks the pinned runtime dependency list for known vulnerabilities; it is not a complete security assessment. `.github/workflows/ci.yml` runs tests, migration checks, and the audit, then has a separate Docker build/non-root/health smoke job when used in a GitHub repository.

## Docker with local PostgreSQL

Docker Desktop / Docker Compose is required for this route:

```sh
python scripts/make_local_env.py
docker compose up --build -d
docker compose exec app python manage.py seed_demo
```

Open <http://localhost:8080/>. The environment generator creates random local credentials without printing them and refuses to overwrite an existing `.env`. Compose loads that file automatically. Django itself does not load `.env` files.

Compose uses PostgreSQL with a named volume, database health checks, a non-root app, a read-only app root filesystem, temporary `/tmp` storage, and CPU/memory limits. Its DEBUG=1 configuration is specifically for this localhost HTTP demo. For VibeHub use DEBUG=0, PostgreSQL, and the platform HTTPS hostname.

```sh
docker compose down
```

Stopping containers retains the PostgreSQL volume. Do not add `-v` unless you intend to delete local database data.

The Dockerfile uses a fixed Python base tag, installs dependencies before source code, collects hashed static files, listens on `PORT`, and uses Gunicorn with a 20-second graceful shutdown timeout. `RUN_MIGRATIONS=1` initializes the single-instance baseline before startup; for a multi-replica deployment, run migrations once and set it to `0` on app replicas.

## Deployment configuration

See `docs/VIBEHUB_DEPLOYMENT.md` for the exact environment contract. Key settings:

| Variable | Purpose |
| --- | --- |
| `DJANGO_DEBUG` | `1` locally; `0` on VibeHub |
| `DJANGO_SECRET_KEY` | Required secret for production |
| `DATABASE_URL` | Required PostgreSQL connection URL for production |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated hostnames, without schemes; include localhost and 127.0.0.1 for internal probes |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | HTTPS origin of the deployed application |
| `DJANGO_TRUST_PROXY` | Enable only when the deployment is behind the platform's trusted HTTPS proxy |
| `PORT` | HTTP port; default 8080 in the container |
| `WEB_CONCURRENCY` | Gunicorn worker count; default 2 |
| `RUN_MIGRATIONS` | Whether the container runs migrations before startup; default 1 |

`GET /healthz` checks the running application and returns 200. `GET /readyz` checks database connectivity and returns 200 or 503 without exposing connection details. These endpoints require no login.

`deploy/kubernetes.yaml` is an optional manifest template illustrating probes, ConfigMap/Secret references, a non-root container, and requests/limits. Replace its hostname/image and create the referenced Secret before using it. It is not a claim that a Kubernetes cluster has been provisioned.

## Code map

| Path | Responsibility |
| --- | --- |
| `core/models.py` | Relationships and status rules |
| `core/csv_engine.py` | CSV parser and four deterministic checks |
| `core/services.py` | Run snapshots, QA finalization, copies, and reordering |
| `core/forms.py` | Input validation and project-scoped choices |
| `core/views.py`, `core/urls.py` | HTTP workflows and board JSON |
| `templates/`, `static/` | English interface and responsive styling |
| `core/tests/` | Automated code verification |
| `core/management/commands/seed_demo.py` | Repeatable synthetic demo setup |
| `docs/` | Scope mapping, responsibilities, deployment, and verification |

## Course scope and current limits

`docs/REQUIREMENTS_MAPPING.md` maps the implementation to the five feature groups in the briefing. The briefing lists FR-01-24 in groups; no individual detailed specification was supplied.

This first version is a shared course-demo workspace. Login and project-level roles, AI features, Excel, automatic correction, and large-file processing remain outside its scope. PM, BA, and QA workflows are implemented without pretending that two developers require three accounts.

See [verification results](docs/VERIFICATION.md), [course requirements](docs/REQUIREMENTS_MAPPING.md) and the [AI usage log](AI_USAGE_LOG.md).

## Technical references

- [Django documentation](https://docs.djangoproject.com/en/5.2/)
- [Python CSV module](https://docs.python.org/3.12/library/csv.html)
- [PyPA pip-audit](https://github.com/pypa/pip-audit)

## Delete, evidence and form updates

Apply migrations through 0004_delete_and_trash with python manage.py migrate. See [deployment notes](docs/VIBEHUB_DEPLOYMENT.md) for evidence setup. Use this version on top of the original main branch with core migration 0001, without mixing in the separate reporting prototype.

- Delete opens a confirmation dialog. Cancel leaves the record intact. Restore from Recently Deleted within 15 days.
- Removing a step changes the definition. Saved snapshots remain intact. A cancelled draft can be restored from Run history. Unsubmitted notes and file selections are lost. Final decisions cannot be edited. Explicit deletion through Recently Deleted also removes the saved snapshot after 15 days.
- During QA review, enter the evidence key and choose a PNG, JPEG, TXT or LOG per step (512 KiB per file, four files total). Download from Run history → View with the same key. Use synthetic files only. This shared workspace has no individual accounts.
- JavaScript blocks repeated submits of the pending form and restores controls on browser navigation. The existing transaction and row lock protect final QA decisions. Different tabs or direct HTTP calls can still submit duplicate creation requests.

### Demo talking points

1. Delete moves records to Recently Deleted for 15 days before permanent deletion.
2. A reviewer can attach a screenshot or a log to a test step. We store it in the database and require a team key for file access.
3. We disable the submit button while the form is being sent. The server also checks whether a test run has already been saved.

### Cancelling changes

Select **Cancel** to leave a create, edit or CSV upload form without saving. A new test opened from a requirement returns there. **Remove file** clears only that step's pending evidence before submission. **Review later** keeps the draft, while **Cancel draft** marks it cancelled. Neither saves unsubmitted notes or file selections. Final results and saved evidence stay unchanged.

### Recently Deleted and recovery

1. Choose **Delete** on the project, epic, requirement, test case or sprint. Review the scope and confirm **Delete**.
2. For a step, use **Delete** on the test page. For a draft or saved run, use **Delete** in Run History. For a saved attachment, open the run and use **Delete Attachment**.
3. Open **Recently Deleted** in the sidebar to see Deleted On and Recovery Deadline. Choose **Restore** and confirm before 15 days have elapsed. Restore parents first. A separately trashed child keeps its earlier deadline.
4. After 15 days, the next cleanup permanently deletes the item and all owned records, including saved runs, step results and evidence. Sprints own memberships only. Removing a step changes the test version without rewriting historical snapshots. Restored steps reuse their previous position if free or move to the end. Removing a run can change the current status.

The default WSGI server checks at startup and every five minutes while running, even without traffic. Downtime delays cleanup without extending the restore deadline. The local launchers seed example data only when creating the database. For a shared deployment configure DATACHECK_TRASH_KEY as a private secret. See docs/VIBEHUB_DEPLOYMENT.md.

### Immediate deletion

In Recently Deleted, choose Restore or Delete Permanently. Permanent deletion requires a separate confirmation and removes the item and its owned contents immediately. Cancelling leaves the original 15-day deadline unchanged. A confirmation expires after 15 minutes. Reopen it if needed. In production the same private DATACHECK_TRASH_KEY is required for all three actions.
