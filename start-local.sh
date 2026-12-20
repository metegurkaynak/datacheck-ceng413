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
if [ -z "${DATACHECK_EDITOR_KEY:-}" ]; then
    DATACHECK_EDITOR_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(24))')"
    export DATACHECK_EDITOR_KEY
    printf 'Temporary local DATACHECK_EDITOR_KEY: %s\n' "$DATACHECK_EDITOR_KEY"
fi
if [ -z "${DATACHECK_EVIDENCE_KEY:-}" ]; then
    DATACHECK_EVIDENCE_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(24))')"
    export DATACHECK_EVIDENCE_KEY
    printf 'Temporary local DATACHECK_EVIDENCE_KEY: %s\n' "$DATACHECK_EVIDENCE_KEY"
fi
if [ -z "${DATACHECK_TRASH_KEY:-}" ]; then
    DATACHECK_TRASH_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(24))')"
    export DATACHECK_TRASH_KEY
    printf 'Temporary local DATACHECK_TRASH_KEY: %s\n' "$DATACHECK_TRASH_KEY"
fi
if [ -z "${DATACHECK_EVIDENCE_KEY:-}" ]; then
    DATACHECK_EVIDENCE_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(24))')"
    export DATACHECK_EVIDENCE_KEY
    printf 'Temporary local DATACHECK_EVIDENCE_KEY: %s\n' "$DATACHECK_EVIDENCE_KEY"
fi
seed_demo=0
if [ ! -f var/db.sqlite3 ]; then seed_demo=1; fi
.venv/bin/python manage.py migrate --noinput
if [ "$seed_demo" = 1 ]; then .venv/bin/python manage.py seed_demo; fi
printf '\nDataCheck: http://127.0.0.1:8000/\n'
exec .venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload
