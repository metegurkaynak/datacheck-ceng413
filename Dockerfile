FROM python:3.12.16-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=0 \
    PORT=8080

# Apply operating system security updates
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get upgrade -y \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./

# Install dependencies and remove unused packaging tools
RUN python -m pip install --no-cache-dir --upgrade "pip==26.3.1" \
    && python -m pip install --no-cache-dir -r requirements.txt \
    && python -m pip check \
    && python -m pip uninstall -y setuptools pip \
    && groupadd --gid 10001 datacheck \
    && useradd --uid 10001 --gid 10001 --no-create-home datacheck

COPY . .

RUN DJANGO_DEBUG=1 DJANGO_STATIC_MANIFEST=1 python manage.py collectstatic --noinput \
    && mkdir -p /app/var \
    && chown -R 10001:10001 /app/var \
    && chmod +x /app/docker-entrypoint.sh

USER 10001:10001

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.environ.get('PORT','8080')+'/healthz',timeout=3)"

ENTRYPOINT ["/app/docker-entrypoint.sh"]