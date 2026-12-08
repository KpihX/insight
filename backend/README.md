# sapient-ai backend ⚙️

> `sapient-ai` backend is the n8n-first operational layer of the project.

It ingests fragmented school communication, classifies it into a shared event model, stores canonical event records, and exposes the API consumed by the frontend.

```text
incoming source
    -> normalized event
    -> context enrichment
    -> LLM classification
    -> MongoDB persistence
    -> dashboard APIs
```

The visible frontend that consumes this backend is documented separately:

- [README.md](../README.md)
- [frontend/README.md](../frontend/README.md)

Public naming note:

```text
frontend product brand -> Sapient-AI
backend runtime name   -> sapient-ai
```

That unified brand is intentional: the visible product, n8n workflow names,
storage keys and published backend contracts all share the same sapient-ai identity.

## What lives here 🗂️

```text
backend/
├── README.md
├── package.json
├── docker-compose.yml
├── .env.n8n.example
├── wa-bridge.js
├── wa-auth/                  # runtime state, Git-ignored
├── scripts/
└── n8n/
```

## Runtime split 🌐

### Published workflows

- `sapient-ai — Read API v1.0`
- `sapient-ai — Action API v1.0`

### Manual workflows

- `sapient-ai — Ingestion v1.0`
- `sapient-ai — Demo Seed v1.0`
- `sapient-ai — Demo Reset v1.0`

That split is intentional for hackathon safety:

```text
published
-> safe read/write API routes for the frontend

manual
-> live ingestion and demo preparation, triggered on demand
```

## Backend responsibilities 🏛️

The backend owns:

- IMAP / WhatsApp / webhook ingestion,
- LLM-backed event classification,
- MongoDB event storage,
- Qdrant semantic storage,
- read APIs for dashboard views,
- action APIs for `handled` and `archive`,
- demo reset and seed workflows,
- and the WhatsApp relay runtime.

## API surface 🔌

Base URL:

```text
https://nextgen-n8n.westeurope.cloudapp.azure.com/webhook
```

Published routes:

```text
GET  /dashboard/brief
GET  /dashboard/feed
GET  /dashboard/event?id=...
POST /dashboard/action
```

The detailed contract, including `assist.calendar_patch`, is documented in:

- [n8n/api.md](n8n/api.md)

## WhatsApp bridge

The bridge entrypoint is:

- [wa-bridge.js](wa-bridge.js)

It uses Baileys and stores runtime auth state in:

```text
backend/wa-auth/
```

Important behavior:

```text
start bridge
   -> request pairing code
   -> phone: Linked Devices
   -> enter pairing code
   -> bridge forwards inbound messages to n8n
```

This repository documents the flow and ships the runtime code, but the auth state itself is local-only and must never be committed.

## Local reconstruction

### 1. Infrastructure

Bring up the local dependencies:

```bash
cd backend
docker compose up -d
```

This starts:

- MongoDB
- Qdrant
- n8n

### 2. n8n environment

Create a local environment file from the template:

```bash
cp .env.n8n.example .env.n8n
```

Then adjust the values for your machine and credentials.

At minimum, review:

- MongoDB connection details
- Qdrant connection details
- n8n host/base URL
- model credentials used by the classification step
- webhook endpoints used by the WhatsApp bridge

### 3. Workflow reconstruction

The repository does not ship raw n8n export JSON files yet. Instead, it ships:

- workflow blueprints,
- local copies of key Code node scripts,
- demo fixtures,
- seed data,
- API contracts,
- and architectural notes.

Start here:

- [n8n/README.md](n8n/README.md)
- [n8n/workflows/README.md](n8n/workflows/README.md)
- [n8n/nodes/README.md](n8n/nodes/README.md)

## Demo operations

### Reset demo state

In n8n:

```text
sapient-ai — Demo Reset v1.0
-> run "Reset demo data"
```

### Seed demo state

In n8n:

```text
sapient-ai — Demo Seed v1.0
-> run "Seed Demo Data"
```

### Smoke-test the published API

```bash
cd backend
./scripts/api_smoke_test.sh
```

The target state is:

```text
Passed: 9
Failed: 0
```

## Current live demo path

The strongest end-to-end demo path is now:

```text
WhatsApp sender alias kπx-labs
-> resolved as David Brown (admin)
-> message names Sarah Lee explicitly
-> Gemini returns inferred_receivers + calendar_patch
-> Parse Classified Event writes final receivers + assist.calendar_patch
-> frontend opens the scheduling dialog for staff_1
```

## Backend documentation map

- [n8n/architecture.md](n8n/architecture.md) — end-to-end pipeline
- [n8n/api.md](n8n/api.md) — published API contract
- [n8n/schema_db.md](n8n/schema_db.md) — MongoDB model
- [n8n/source.md](n8n/source.md) — input channels and demo inputs
- [n8n/internal.md](n8n/internal.md) — operational notes and workflow inventory
- [CHANGELOG.md](../CHANGELOG.md) — project evolution log
- [TODO.md](../TODO.md) — project roadmap and pending work

## Production runtime (FastAPI) 🚀

The n8n-first pipeline is preserved, and a canonical FastAPI service now runs the
same contract locally and in production. Both are started by the root Compose file.

```text
backend/
├── Dockerfile              multi-stage: Node bridge + uv environment + slim runtime
├── config.jsonc            non-secret settings, model ids and endpoints
├── pyproject.toml / uv.lock pinned Python dependencies
├── src/sapient_api/        FastAPI app, storage adapter, inference, demo helpers
│   └── api/
│       ├── main.py         routes: dashboard, webhooks, demo, health
│       ├── ingest.py       normalize -> pre-classify -> finalize
│       ├── classifier.py   NVIDIA NIM via OpenAI-compatible API + heuristic fallback
│       ├── read.py         brief/feed/detail projections (n8n-equivalent)
│       ├── actions.py      handled / archive lifecycle
│       ├── db.py           MongoDB store + in-process test store
│       ├── demo.py         deterministic seed / reset
│       ├── mailer.py       IMAP intake + SMTP delivery
│       └── whats.py        outbound WhatsApp via the bridge HTTP surface
├── wa/bridge.mjs           Baileys bridge: /health, /status, /send, /pair
├── data/seed/              baseline events for demo reset
└── n8n/workflows/import/   exportable workflows auto-imported by n8n
```

### Inference

`NVIDIA_API_KEY` activates the NVIDIA NIM OpenAI-compatible endpoint configured in
`backend/config.jsonc` (`model`, `base_url`, `temperature`). The model returns
category, urgency, receivers and `assist.calendar_patch`. Without a key, or if the
call fails, a deterministic classifier keeps the full flow working and records
`classifier_backend: "heuristic"` on the event. Secrets are never logged.

### WhatsApp and mail

The Baileys bridge owns the protocol, persists auth state on a named volume and
posts real inbound messages to `POST /webhooks/whatsapp`. Outbound messages go
through `POST /whatsapp/send` to the bridge's `/send`. The mail adapter polls IMAP
(`IMAP_*`) and sends through SMTP (`SMTP_*`), exposed as `POST /webhooks/email` and
`POST /mail/send`. Leaving `IMAP_HOST` / `SMTP_HOST` empty disables each side.

### Demo reset

`POST /demo/reset` (aliases `/api/demo/reset`, `/api/admin/reset`) clears the three
collections and re-applies the deterministic seed — the same philosophy as
stock-ai and the original `sapient-ai — Demo Reset v1.0` workflow. `POST /demo/seed`
is idempotent.

### Tests

```bash
cd backend
MAX_SECS=600 ~/.agents/skills/k-agy/scripts/test-guard.sh \
  uv run pytest -q -p no:cacheprovider
```
