# The API image. Railway builds this file for every service in the project (the
# API and the three scheduled commands), because they are one process with four
# start commands, not four applications.
#
# The base is uv's own image: the interpreter is Python 3.14 and the install is
# the lockfile's, so the container resolves the same versions `uv sync` gives a
# developer and never falls back to pip.
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Minimal system libraries required by opencv-python-headless / RapidOCR.
RUN apt-get update && \
    apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && \
    rm -rf /var/lib/apt/lists/*

# Dependencies first, so this layer survives a change to the source.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Pre-download RapidOCR ONNX models into the image so the first KYC request
# does not download them at runtime or race between Gunicorn workers.
RUN .venv/bin/python -c "from rapidocr import RapidOCR; RapidOCR()"

COPY . .

# The Django admin's assets are collected at build time, so a running container
# never writes them: a deployment serves an immutable image, and two replicas
# cannot disagree about what `/static/` holds. The secret below is a build-time
# placeholder — `collectstatic` loads the settings module and the settings
# refuse to load without a key — and nothing ever signs with it.
RUN DJANGO_SECRET_KEY=build-only-not-a-secret \
    .venv/bin/python manage.py collectstatic --noinput

EXPOSE 8000

# The service's start command (in `.railway/railway.ts`) replaces this, because
# it must bind Railway's `$PORT`. This is what `docker run` gets.
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "2", \
     "--timeout", "30", \
     "--graceful-timeout", "30", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]
