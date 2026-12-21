# syntax=docker/dockerfile:1

# --- Stage 1: build the frontend -------------------------------------------
FROM node:22-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- Stage 2: build the Python wheel (with the frontend bundled) -----------
FROM python:3.12-slim AS wheel
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /build
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ ./src/
COPY --from=frontend /build/frontend/dist/ ./src/beanlens/static/
RUN uv build --wheel --out-dir /dist

# --- Stage 3: runtime -------------------------------------------------------
FROM python:3.12-slim
LABEL org.opencontainers.image.title="Beanlens" \
      org.opencontainers.image.description="A modern, local-first web UI for Beancount ledgers" \
      org.opencontainers.image.source="https://github.com/jonahar/beanlens" \
      org.opencontainers.image.licenses="MIT"

RUN useradd --create-home --uid 10001 beanlens
COPY --from=wheel /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm /tmp/*.whl

USER beanlens
EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/', timeout=4)"

# Inside the container Beanlens binds all interfaces so the published port
# can reach it; exposure is controlled by how you publish the port on the
# host (bind it to 127.0.0.1 and/or put an authenticating reverse proxy in
# front — Beanlens has no login yet). Extra CLI flags and the ledger path
# are passed as container arguments, e.g.:
#   docker run ... ghcr.io/jonahar/beanlens --prefix /beanlens /ledger/main.beancount
ENTRYPOINT ["beanlens", "--host", "0.0.0.0", "--allow-insecure-remote"]
CMD ["/ledger/ledger.beancount"]
