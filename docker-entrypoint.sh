#!/bin/sh
set -eu

if [ "${RUN_MIGRATIONS:-1}" = "1" ]; then
    python manage.py migrate --noinput
fi

exec gunicorn config.wsgi:application \
    --bind "0.0.0.0:${PORT:-8080}" \
    --workers "${WEB_CONCURRENCY:-2}" \
    --threads 2 \
    --timeout 30 \
    --graceful-timeout 20 \
    --no-control-socket \
    --access-logfile - \
    --error-logfile - \
    --worker-tmp-dir /tmp
