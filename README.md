# SapientAI frontend + insight backend ✨

> **lightweight by design**

This monorepo is now organized around two explicit layers:

```text
frontend/ -> the visible SapientAI teacher-facing product surface
backend/  -> the insight n8n-first ingestion, storage, and API layer
```

The current frontend source of truth lives directly in this repository under `frontend/`.

## Live links 🌐

- Web application: [SapientAI on Vercel](https://insight-rose.vercel.app)
- Documentation mirror: [SapientAI presentation](https://kpihx.github.io/insight-presentation/#/README.md)

That split is intentional:

```text
teacher experience and visual demo
-> frontend/

communication ingestion + classification + persistence + APIs
-> backend/
```

## Repository map 🗂️

```text
insight/
├── README.md
├── frontend/
├── backend/
├── presentation/  -> local GitHub Pages mirror (separate local repo)
└── refs/
```

## Where to start 🧭

- [README.md](README.md) — monorepo overview and documentation map
- [frontend/README.md](frontend/README.md) — UI structure, local development, current API wiring, and demo behavior
- [backend/README.md](backend/README.md) — n8n runtime, published API, WhatsApp bridge, demo workflows, and local redeploy instructions
- [CHANGELOG.md](CHANGELOG.md) — project evolution log
- [TODO.md](TODO.md) — current roadmap

## Project posture 🏛️

The frontend and backend are intentionally decoupled:

```text
SapientAI frontend refresh
-> calls published backend routes

backend
-> remains the canonical insight ingestion + event system
```

The backend is documented as the source of truth for:

- event ingestion,
- demo seeds and reset,
- the dashboard read API,
- the action API,
- the WhatsApp bridge runtime,
- and the local reconstruction instructions for another n8n instance.

## Current demo posture 🌬️

The repository is currently aligned around one concrete live flow:

```text
WhatsApp admin message
-> n8n ingestion
-> bounded receiver inference
-> explicit calendar_patch
-> frontend scheduling dialog
-> validated overlay in Home + Calendar
```

The SapientAI frontend is deployed on Vercel, while the backend remains hosted through the published n8n endpoints and still keeps the `insight` runtime naming for workflow stability.

## Provenance note 📦

`refs/` keeps provenance material only:

- old prototype traces,
- pitch assets,
- and temporary artifacts that should not define the current runtime.

For implementation work, always start in `frontend/` or `backend/`.

## Production stack 🏗️

The monorepo now ships a reproducible, provider-agnostic stack. See [ARCHITECTURE.md](ARCHITECTURE.md) for the full topology.

```text
frontend/ (Vite + nginx)  ->  insight-api (FastAPI)  ->  MongoDB + Qdrant
                                      |
                                      +--> NVIDIA NIM (OpenAI-compatible, NVIDIA_API_KEY)
                                      +--> WhatsApp bridge (Baileys) + IMAP/SMTP mail
                                      +--> n8n (auto-imported proxy workflows)
```

Everything is configurable through root `.env` (template: `.env.example`) and `backend/config.jsonc`:

```text
Secrets/overrides : NVIDIA_API_KEY, IMAP_*, SMTP_*, WA_PHONE, public Traefik hosts
Defaults/models   : backend/config.jsonc
Ports             : docker-compose.override.example.yml (local only)
```

### Local run (exact)

```bash
cd insight
make setup                  # copies .env + override templates, installs deps
# fill NVIDIA_API_KEY in .env (optional locally: deterministic fallback is used)
make up                     # builds and starts mongo, qdrant, api, wa-bridge, n8n, frontend
make smoke                  # 9 published-API checks against http://localhost:8000
make demo-reset             # restore the deterministic demo baseline
```

Surfaces:

```text
Frontend   http://localhost:3000
API        http://localhost:8000  (/health, /dashboard/*, /demo/reset)
WhatsApp   http://localhost:3001  (/health, /status, /send, /pair)
n8n        http://localhost:5678
```

In production, publish only the Traefik `proxy` network and set `INSIGHT_API_HOST`,
`INSIGHT_FRONTEND_HOST`, `INSIGHT_N8N_PUBLIC_HOST` and `VITE_API_BASE_URL` in `.env`.
The frontend's visual design, copy and UX were not changed: only its API base URL
and environment wiring were adapted to the new backend.

### Verification

```bash
make config                 # docker compose config -q
MAX_SECS=600 ~/.agents/skills/k-agy/scripts/test-guard.sh \
  bash -c 'cd backend && uv run pytest -q -p no:cacheprovider'
docker compose build api frontend
```
