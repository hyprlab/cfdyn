"""Gunicorn entrypoint: `gunicorn app.wsgi:app`."""

from . import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(__import__("os").environ.get("CFDYN_PORT", 8787)))
