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
