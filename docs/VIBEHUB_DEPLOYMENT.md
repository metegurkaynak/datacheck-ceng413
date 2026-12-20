# VibeHub deployment

[Open DataCheck](https://ceng413-230212058.okan-uni.atptech.services/) · [Verification record](VERIFICATION.md)

The web service uses port 8080 and managed PostgreSQL. Kubernetes probes can send the pod IP as the HTTP host. When KUBERNETES_SERVICE_HOST is present, Django adds the local IP addresses resolved from the pod hostname to its allowed hosts. Keep the public hostname configured separately.

## Deployment checklist

1. Review the code and run the tests and dependency audit from README.
2. Use the Dockerfile as the container build entry point.
3. Provision the VibeHub PostgreSQL database required by the briefing.
4. Configure environment variables privately in the platform; do not paste their values into chat or commit them.

## Environment

| Variable | Deployment setting |
| --- | --- |
| `DJANGO_DEBUG` | `0` |
| `DATACHECK_EDITOR_KEY` | A new private Secret for Editor Access. Missing or empty keeps the app read-only. |
| `DJANGO_SECRET_KEY` | A privately generated random signing key |
| `DATABASE_URL` | The platform-supplied PostgreSQL connection URL; retain any platform-required TLS options |
| `DJANGO_ALLOWED_HOSTS` | The exact application hostname plus `localhost,127.0.0.1` for internal probes |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://` followed by the exact application hostname |
| `DJANGO_TRUST_PROXY` | `1` only when the platform's trusted proxy terminates HTTPS and sets X-Forwarded-Proto |
| `PORT` | Platform-selected listening port; default 8080 |
| `RUN_MIGRATIONS` | `1` for this single-instance baseline; use a separate migration job before multiple replicas |
| `WEB_CONCURRENCY` | Default 2; adjust against the platform resource allocation |

To generate a signing key locally, use Python's `secrets` module and enter it directly into the platform secret setting. Do not add the generated value to this document.

The image uses `docker-entrypoint.sh`, applies migrations, and execs Gunicorn. Gunicorn receives SIGTERM directly and has a 20-second graceful timeout. No database credentials or runtime signing keys are required to build static assets.

## Platform checks

- Configure liveness on `/healthz` and readiness on `/readyz`.
- Supply CPU/memory limits; the included template starts at 100m/128Mi requests and 500m/256Mi limits.
- After deployment, check the home page, static CSS, both health endpoints, and a complete CSV upload/review/save flow.
- Create a project/run, restart the app, and confirm the PostgreSQL data remains.
- Inspect actual build logs and any FINDING entries before treating a platform build as accepted.
- Record the real deployment URL and checks in `VERIFICATION.md`.

## Kubernetes template

If the platform accepts Kubernetes manifests, `deploy/kubernetes.yaml` illustrates the relevant settings. Replace the image and hostname and create a Secret named `datacheck-secrets` containing `DJANGO_SECRET_KEY` and `DATABASE_URL`. No real Secret manifest is supplied. Use the platform's supported deployment method when it does not accept raw manifests.

The local `.env` generator and DEBUG=1 Compose setup are for localhost development; they are not a production configuration to upload unchanged.

## Upgrade from core 0001

1. Back up PostgreSQL before deployment. Build the updated source and review the CI and image scan results.
2. Configure DATACHECK_EDITOR_KEY as a private Secret. Only share it with trusted editors.
3. The single-replica entrypoint runs migrations by default. If RUN_MIGRATIONS is 0, run python manage.py migrate once before switching traffic. Migration 0004 removes the archive flags. Plan a maintenance window and stop old workers before migrating. Previously archived items become active unless already in Recently Deleted. Existing trash deadlines stay unchanged. Check sprint totals after migration. A rollback that needs the old flags requires the pre-upgrade backup.
4. Verify /healthz and /readyz, prior saved runs, delete and restore, and one synthetic attachment download after restart.

Evidence is stored in the application database. Each file is limited to 512 KiB. PNG and JPEG signatures and UTF-8 text are checked. Downloads are forced as binary files. This is not malware scanning. Evidence requires Editor mode. Saved QA notes remain visible to viewers. Monitor storage and set gateway request limits. Do not use this demo for confidential data.

### Recently Deleted release (migration 0004_delete_and_trash)

- Back up the database before deployment. Run python manage.py migrate before serving requests. The migration preserves existing per-project requirement numbers. Deleted numbers are not reused. Keep RUN_MIGRATIONS enabled for the standard single-replica setup.

- A confirmed move to Recently Deleted starts a 15-day deadline for the entire owned subtree, including saved runs and attachments. Changing or removing the key does not stop previously scheduled deletion. Keep the key available for restores.
- The supplied WSGI processes start cleanup after loading Django, then retry at five-minute intervals. Leave Gunicorn preload disabled. Check logs for "Recently Deleted cleanup failed" and verify the health endpoints after rollout. If no worker runs, expired rows are cleaned on the next startup.
- Smoke test with disposable records. Confirm that cancelling leaves records untouched, then move and restore one item. Do not test permanent deletion on real project data.

### Immediate deletion

Any editor can permanently delete records from Recently Deleted after confirmation. Test with disposable records only.



### Repeated incorrect keys

Apply migration 0005_keyattempts before serving requests. Each group of five incorrect entries triggers a wait of 1, 5, 15, 30, 60, 120, 240, then 480 minutes (maximum). A correct key after the wait resets the progression. Attempts during a wait do not extend it. Database counters are scoped to the browser cookie. Clearing cookies or changing browsers starts a separate counter. This is a demo safeguard, not account-level enforcement. Cleanup removes inactive counters after 30 days.

### Viewer and Editor access (v18)

1. Keep the existing DATACHECK_EDITOR_KEY. For a new installation generate one with `py -c "import secrets; print(secrets.token_urlsafe(32))"` and store it as a private Secret.
2. Deploy the updated image. There is no additional schema migration after v16. Until the new image is live the old editing rules still apply.
3. Open a private window. Check that projects, requirements, boards and saved results are visible, editing controls are hidden and /projects/new/ returns 403.
4. Choose **Editor Access**. Enter the Editor Key and check **New Project** appears. A second independent browser session must remain read-only. The editor key has its own five-attempt cooldown.
5. **Switch to Viewer** closes the editing session across tabs. The server also expires access after 30 minutes of inactivity. Automatic board refreshes do not count as activity. Save unfinished forms before leaving.
6. Verify evidence access and confirmation dialogs as an editor. After rollout verification, remove the obsolete DATACHECK_TRASH_KEY and DATACHECK_EVIDENCE_KEY secrets. Keep the Django signing key and database configuration unchanged.

Local launchers generate and display a temporary Editor Key if unset. For an existing Compose workspace, add DATACHECK_EDITOR_KEY to the private .env file and recreate the app container. For a new one, scripts/make_local_env.py creates the Editor Key. Never commit .env.
