FROM python:3.12-slim

# Passed by the release build; the runtime version always comes from
# app/__init__.py, which is the single source of truth.
ARG VERSION=dev
LABEL org.opencontainers.image.title="cfdyn" \
      org.opencontainers.image.description="Web console for favonia/cloudflare-ddns: manage domains, tokens and setup from a browser" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.source="https://github.com/hyprlab/cfdyn" \
      org.opencontainers.image.licenses="AGPL-3.0-only"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CFDYN_DATA_DIR=/data \
    CFDYN_SECRETS_DIR=/secrets

WORKDIR /srv

COPY requirements.txt .
# Nothing installs packages once the image is built, so pip goes, and with it
# the copy ensurepip would bring it back from.
RUN pip install --no-cache-dir -r requirements.txt \
    && pip uninstall -y --root-user-action=ignore pip \
    && rm -rf /usr/local/lib/python3*/ensurepip

COPY app ./app

VOLUME ["/data", "/secrets"]
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8787/healthz', timeout=4).status==200 else 1)"

# Single worker: the background monitor thread must not be duplicated across processes.
CMD ["gunicorn", "--bind", "0.0.0.0:8787", "--workers", "1", "--threads", "8", \
     "--worker-class", "gthread", "--timeout", "120", "--access-logfile", "-", \
     "app.wsgi:app"]
