#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install -r requirements.txt
export DJANGO_DEBUG=1
unset DATABASE_URL
if [ -z "${DJANGO_SECRET_KEY:-}" ]; then
    DJANGO_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export DJANGO_SECRET_KEY
fi
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py seed_demo
printf '\nDataCheck: http://127.0.0.1:8000/\n'
exec .venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
