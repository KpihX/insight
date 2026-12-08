# syntax=docker/dockerfile:1

# Stage 1: WhatsApp bridge dependencies (Baileys), resolved from the committed lockfile.
FROM node:22-bookworm-slim AS wa-builder
WORKDIR /wa
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --no-audit --no-fund
COPY wa ./wa

# Stage 2: Python virtual environment, resolved from the committed uv.lock.
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim AS py-builder
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY config.jsonc ./config.jsonc
COPY n8n/data/seed ./n8n/data/seed
COPY data/seed ./data/seed
RUN uv sync --frozen --no-dev

# Stage 3: slim runtime carrying both the Python API and the Node bridge.
FROM python:3.14-slim-bookworm AS runtime
WORKDIR /app
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates tzdata \
 && rm -rf /var/lib/apt/lists/*

COPY --from=py-builder /app/.venv /app/.venv
COPY --from=py-builder /app/src /app/src
COPY --from=py-builder /app/config.jsonc /app/config.jsonc
COPY --from=py-builder /app/n8n/data/seed /app/n8n/data/seed
COPY --from=py-builder /app/data/seed /app/data/seed
COPY --from=wa-builder /wa/node_modules /app/wa/node_modules
COPY wa/bridge.mjs /app/wa/bridge.mjs
COPY --from=node:22-bookworm-slim /usr/local/bin/node /usr/local/bin/node

ENV PATH="/app/.venv/bin:/usr/local/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    INSIGHT_CONFIG_FILE=/app/config.jsonc \
    INSIGHT_WA_URL=http://localhost:3001 \
    WA_AUTH_PATH=/app/wa-state

EXPOSE 8000 3001

# One container, one API process; the bridge is supervised in-process and
# restarted automatically. Compose also exposes a dedicated wa-bridge service
# that overrides the command with the same supervised loop.
CMD ["sh", "-c", "(cd /app/wa && while true; do node bridge.mjs; code=$?; echo \"[wa] bridge exited code=$code, restarting in 2s...\"; sleep 2; done) & exec insight-api"]
