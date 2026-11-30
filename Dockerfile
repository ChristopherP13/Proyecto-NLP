FROM ghcr.io/astral-sh/uv@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv
FROM python:3.14.2-slim-bookworm@sha256:e87711ef5c86aaeaa7031718a69db79d334d94c545c709583f651b8185870941

COPY --from=uv /uv /uvx /bin/

RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /home/app --create-home app \
    && mkdir -p /opt/venv /tmp/uv-cache /workspace /home/app/.pymepilot \
    && chown -R app:app /opt/venv /tmp/uv-cache /workspace /home/app/.pymepilot

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

USER app
WORKDIR /workspace

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev
COPY --chown=app:app app ./app
COPY --chown=app:app streamlit_app.py ./streamlit_app.py
COPY --chown=app:app .streamlit ./.streamlit

EXPOSE 8501

CMD ["uv", "run", "--locked", "--no-sync", "streamlit", "run", "streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
