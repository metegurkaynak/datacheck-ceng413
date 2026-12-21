# DataCheck

**CENG413 · Software Quality Standards · Istanbul Okan University**

[Open the VibeHub demo](https://ceng413-230212058.okan-uni.atptech.services/) · [Try the sample files](samples/) · [View the CI workflow](.github/workflows/ci.yml)

DataCheck helps teams decide whether a CSV delivery meets their requirements. Each requirement links to test cases, each test case contains ordered steps, and each run records the observations and the reviewer's decision. The sprint board reflects the latest saved results.

In the **Product Data Migration** example, a notebook costs `-10`. The price passes the numeric check but fails the minimum-price check. After the supplier corrects the price to `10`, a reviewer can run the same test again and compare both deliveries in **Run History**.

## Quick start

Run commands from the repository root, where `manage.py` is located. Choose one local setup. The local SQLite database, Docker Compose database and hosted VibeHub database have separate records.

### Python and SQLite

Use Python 3.12 or 3.13 with virtual environment support. The first launch requires internet access to install dependencies.

**Windows Command Prompt**

```bat
start-local.bat
```

**Linux or macOS**

```sh
sh start-local.sh
```

The launcher creates a virtual environment, installs dependencies and applies migrations. When it creates a new SQLite database at `var/db.sqlite3`, it also loads the sample project.

Open [DataCheck on port 8000](http://127.0.0.1:8000/). Select **Editor Access** and enter the temporary Editor Key shown in the terminal. If you already set `DATACHECK_EDITOR_KEY`, use that value instead. Press Ctrl+C to stop the server.

### Docker Compose and PostgreSQL

Install Docker with Compose and Python for the local configuration script. On first setup, generate a private `.env` file. On Windows, replace `python3` with `py`.

```sh
python3 scripts/make_local_env.py
docker compose up -d --build
docker compose ps
```

Once the app is ready, load the sample project and check the database connection.

```sh
docker compose exec app python manage.py seed_demo
curl http://127.0.0.1:8080/readyz
```

Open [DataCheck on port 8080](http://127.0.0.1:8080/) and use the `DATACHECK_EDITOR_KEY` from your local `.env`. The configuration script leaves existing files untouched. The seed command preserves an existing **Product Data Migration** project.

Stop the services with `docker compose down`. The named PostgreSQL volume preserves data between restarts. **Adding `-v` removes the database volume and its records.**

## Try a failed delivery and a correction

Use the local sample project for a repeatable walkthrough. The hosted demo is shared, so its records and results may differ.

1. In **Editor** mode, open **Product Data Migration → Test Cases → Prices Are Numeric and Non-Negative**.
2. Select **Run CSV Check**. Under **Try the Demo Files**, download **Invalid Products** and **Corrected Products**, or use the files in [samples](samples/).
3. Upload `invalid_products.csv` and select **Analyze & Review**. On CSV line 3, product `P002` has a price of `-10`. The numeric step passes and the range step fails.
4. Confirm the observations with **Save QA Results**. Open the sprint board to see the failed requirement.
5. Repeat the same test with `valid_products.csv`. Both steps pass. Save the results and check that the requirement becomes **Verified**.
6. Open **Run History** to compare the two saved runs. The earlier failure remains available for review.

| Sample file | What to check |
| --- | --- |
| [invalid_products.csv](samples/invalid_products.csv) | Negative price, duplicate product ID and missing product ID |
| [valid_products.csv](samples/valid_products.csv) | Corrected IDs and non-negative numeric prices |
| [non_numeric_prices.csv](samples/non_numeric_prices.csv) | The value `abc` fails the numeric price check |

Each test runs only its configured checks. To detect a duplicate ID, run the uniqueness test on `product_id`.

## Requirements, tests and results

- **Planning.** Group requirements under epics, write measurable acceptance criteria and assign requirements to sprints. Removing a requirement from a sprint preserves its test history.
- **Test design.** Create or copy test cases and order their steps. Available checks include required fields, uniqueness, numeric values, numeric ranges and manual observations.
- **Manual review.** A test with only manual steps can run without a CSV. The reviewer records the result. If any step is automated, a CSV is required.
- **QA review.** Reviewers can add notes and attach evidence. Changing an automated Passed or Failed observation requires an explanation.
- **Drafts.** Use **Review Later** to leave a run awaiting review. **Cancel Draft** marks it as cancelled. Editors can reopen it with **Restore Draft** in Run History.
- **Traceability.** A saved run records the test definition version, step results and review details. For CSV runs, the file name, row count and SHA-256 digest help identify the delivery.

### How status is calculated

For each test case, DataCheck uses the most recently finalized, active run for the current definition version. A new definition needs a new run. Drafts and cancelled runs do not replace the saved result.

| Level | Rule | Status |
| --- | --- | --- |
| Test case | At least one step failed | Failed |
| Test case | Every step passed and at least one step exists | Passed |
| Test case | No current result, or at least one step marked Not Run with no failures | Not Run |
| Requirement | At least one active test case failed | Failed |
| Requirement | Every active test case passed and at least one exists | Verified |
| Requirement | No failed tests, but verification is incomplete or no tests exist | Pending |

Visible project and sprint boards request updated statuses every three seconds. A sprint's planning state remains independent of its test results.

## Access and data handling

DataCheck opens in **Viewer** mode. **Editor Access** grants workspace-wide permissions through one shared Editor Key. The application has no individual user accounts or per-project permissions.

| Action | Viewer | Editor |
| --- | :---: | :---: |
| View projects, requirements, boards and saved results | Yes | Yes |
| Edit records, run tests and save QA decisions | No | Yes |
| Access unfinished runs and cancelled drafts | No | Yes |
| Upload or download evidence | No | Yes |
| Delete, restore or permanently delete records | No | Yes |

Django checks permissions on the server. Without `DATACHECK_EDITOR_KEY`, the workspace stays read-only. Editor access expires after 30 minutes of inactivity. Every five incorrect attempts trigger a progressively longer wait, tracked by browser cookie. Use **Switch to Viewer** before leaving a shared computer.

**Use synthetic data only.** Viewers can read saved QA notes. Keep credentials, personal data and confidential records out of sample files, notes and attachments.

| Input | Limits |
| --- | --- |
| CSV | UTF-8, comma-separated, header row, up to 1 MiB and 5,000 data rows |
| Evidence | PNG, JPEG, TXT or LOG, up to 512 KiB per file and four files per run |

The application retains results and limited error examples. Keep your own copy of the original CSV. Evidence attachments are stored in the database.

### Recently Deleted

Editors can restore deleted records for **15 days** or permanently delete them earlier after confirmation. Deleting a parent also affects its dependent records. Items deleted separately keep their own deadlines and remain listed. If a parent is missing, restore it first.

The application checks for expired records at startup and periodically while running. Downtime can delay cleanup without extending the recovery deadline. Permanent deletion removes associated history and evidence within the item's scope.

## Testing and deployment

With the project virtual environment activated, run the following checks from the repository root. Set `DJANGO_DEBUG=1` for local testing using `set DJANGO_DEBUG=1` in Windows Command Prompt or `export DJANGO_DEBUG=1` in a POSIX shell.

```sh
python -m pip install -r requirements-dev.txt
python manage.py collectstatic --noinput
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
pip-audit --disable-pip --no-deps -r requirements.txt
```

The v18.4 local SQLite test run passed **91 Django tests**. [GitHub Actions](.github/workflows/ci.yml) also audits runtime dependencies and checks that the Docker container starts as a non-root user. See [verification notes](docs/VERIFICATION.md) for additional checks and their scope.

### VibeHub

The deployment runs Django through Gunicorn, serves static assets with WhiteNoise and uses PostgreSQL for persistent storage. The web service listens on port 8080 by default.

| Setting | Purpose |
| --- | --- |
| `DJANGO_DEBUG=0` | Production mode |
| `DATABASE_URL` | PostgreSQL connection supplied by the linked database component |
| `DJANGO_SECRET_KEY` | Private Django signing secret |
| `DATACHECK_EDITOR_KEY` | Shared application editing key, separate from the Django secret |
| `DJANGO_ALLOWED_HOSTS` | Accepted hostnames |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Trusted origins including the HTTPS scheme |
| `RUN_MIGRATIONS=1` | Apply migrations on startup for the single-replica deployment |

Keep secrets in the platform's secret store and exclude local `.env` files from Git. After rollout, check `/healthz` for application health and `/readyz` for database readiness. See the [VibeHub deployment guide](docs/VIBEHUB_DEPLOYMENT.md) for configuration and rollout details.

## Project structure

| Path | Responsibility |
| --- | --- |
| [core/models.py](core/models.py) | Relationships, test versions and status rules |
| [core/csv_engine.py](core/csv_engine.py) | CSV parsing and automated checks |
| [core/services.py](core/services.py) | Test execution, snapshots and QA finalization |
| [core/access.py](core/access.py) and [core/key_limits.py](core/key_limits.py) | Editor sessions and retry limits |
| [core/trash.py](core/trash.py) and [core/evidence.py](core/evidence.py) | Recovery, cleanup and evidence handling |
| [templates](templates/) and [static/core](static/core/) | Django templates, CSS and JavaScript |
| [core/tests](core/tests/) | Automated tests |

## Course documentation

[Requirements mapping](docs/REQUIREMENTS_MAPPING.md) · [Team responsibilities](docs/TEAM_RESPONSIBILITIES.md) · [Viewer and Editor access](docs/VIEWER_EDITOR.md) · [AI usage log](AI_USAGE_LOG.md)

## Development team

- Mete Gürkaynak — 230212058
- Bilal Can Uğur — 230212003
