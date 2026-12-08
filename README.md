# Sapient-AI frontend + sapient-ai backend ✨

> **lightweight by design**

This monorepo is now organized around two explicit layers:

```text
frontend/ -> the visible Sapient-AI teacher-facing product surface
backend/  -> the sapient-ai n8n-first ingestion, storage, and API layer
```

The current frontend source of truth lives directly in this repository under `frontend/`.

## Live links 🌐

- Web application: [Sapient-AI](https://sapient-ai.kpihx-labs.com)
- Documentation mirror: [Sapient-AI presentation](https://kpihx.github.io/sapient-ai-presentation/#/README.md)

That split is intentional:

```text
teacher experience and visual demo
-> frontend/

communication ingestion + classification + persistence + APIs
-> backend/
```

## Repository map 🗂️

```text
sapient-ai/
├── README.md
├── frontend/
├── backend/
├── sapient-ai-presentation/  -> local GitHub Pages mirror (separate local repo)
└── refs/
```

## Where to start 🧭

- [README.md](README.md) — monorepo overview and documentation map
- [frontend/README.md](frontend/README.md) — UI structure, local development, current API wiring, and demo behavior
- [backend/README.md](backend/README.md) — n8n runtime, published API, WhatsApp bridge, demo workflows, and local redeploy instructions
- [CHANGELOG.md](CHANGELOG.md) — project evolution log

## Multi-user setup 🔐

The API and UI are tenant-aware. Every user has an immutable `login`, a
`admin` / `teacher` / `student` role, private WhatsApp session state and
optional Google Workspace tokens. All dashboard, demo and member endpoints
require `Authorization: Bearer <token>` issued by `POST /api/auth/login`.

Deployment secrets belong in the environment (never in the repository):

| Variable | Purpose |
| --- | --- |
| `JWT_SECRET` | Signs access tokens and derives the Fernet key for Google tokens |
| `SAPIENT_ADMIN_PASSWORD` | Bootstraps the default `admin` account (local dev default: `admin`) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Per-user Google OAuth2 app |
| `SAPIENT_FRONTEND_URL` | Post-login redirect base URL |
| `SAPIENT_N8N_EMAIL_WEBHOOK` | n8n target for polled Gmail events (fallback: local ingest) |

New users start with their own empty event feed; they can load demo data from
Settings. Administrators manage accounts from Settings → Members. [OPENCODE]
- [TODO.md](TODO.md) — current roadmap

## Project posture 🏛️

The frontend and backend are intentionally decoupled:

```text
Sapient-AI frontend refresh
-> calls published backend routes

backend
-> remains the canonical sapient-ai ingestion + event system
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

The Sapient-AI frontend is self-hosted in Docker (Vite + Nginx) behind Traefik and Cloudflare Tunnel, while ingestion is orchestrated by the 11-node n8n pipeline and backed by FastAPI + MongoDB under unified `sapient-ai` naming.

## Provenance note 📦

`refs/` keeps provenance material only:

- old prototype traces,
- pitch assets,
- and temporary artifacts that should not define the current runtime.

For implementation work, always start in `frontend/` or `backend/`.

## Production stack 🏗️

The monorepo now ships a reproducible, provider-agnostic stack. See [ARCHITECTURE.md](ARCHITECTURE.md) for the full topology.

```text
frontend/ (Vite + nginx)  ->  sapient-api (FastAPI)  ->  MongoDB (only store)
                                       |
                                       +--> NVIDIA NIM (OpenAI-compatible, NVIDIA_API_KEY)
                                       +--> WhatsApp bridge (Baileys) + IMAP/SMTP mail
                                       +--> n8n (full multi-node ingestion + read/action workflows)
                                            via direct http://sapient-api:8000/internal/* calls
```

The three auto-imported v2.0 workflows — `sapient-ai — Full Ingestion Pipeline v2.0`,
`sapient-ai — Read API v2.0` and `sapient-ai — Action & Reset API v2.0` — run
normalization, enrichment, classification and validation as real n8n nodes.
They call the FastAPI `/internal/*` endpoints over `http://sapient-api:8000`
with no environment-variable expressions, so the same files work locally and in production.

Everything is configurable through root `.env` (template: `.env.example`) and `backend/config.jsonc`:

```text
Secrets/overrides : NVIDIA_API_KEY, IMAP_*, SMTP_*, WA_PHONE, public Traefik hosts
Defaults/models   : backend/config.jsonc
Ports             : docker-compose.override.example.yml (local only)
```

### Local run (exact)

```bash
cd sapient-ai
make setup                  # copies .env + override templates, installs deps
# fill NVIDIA_API_KEY in .env (optional locally: deterministic fallback is used)
make up                     # builds and starts mongo, api, wa-bridge, n8n, frontend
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

In production, publish only the Traefik `proxy` network and set `SAPIENT_API_HOST`,
`SAPIENT_FRONTEND_HOST`, `SAPIENT_N8N_PUBLIC_HOST` and `VITE_API_BASE_URL` in `.env`.
The frontend's visual design, layout, colors and UX are unchanged: only brand copy
and API/environment wiring were updated.

### Verification

```bash
make config                 # docker compose config -q
MAX_SECS=600 ~/.agents/skills/k-agy/scripts/test-guard.sh \
  bash -c 'cd backend && uv run pytest -q -p no:cacheprovider'
docker compose build api frontend
```
