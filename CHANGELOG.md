# CHANGELOG ✨

## [1.7.0] - 2026-12-08 🔐
- [x] Added MongoDB-backed multi-user accounts with immutable logins, PBKDF2 password hashes, JWT bearer auth and admin/teacher/student RBAC.
- [x] Scoped every event, dashboard read/action and demo reset/seed to the authenticated `owner_login`, with legacy unscoped events owned by `admin`.
- [x] Upgraded the Baileys bridge to isolated per-user sessions with QR PNG data URLs; FastAPI proxies and inbound messages carry `owner_login`.
- [x] Added per-user Google OAuth2 with Fernet-encrypted tokens, real Calendar read/create endpoints and a 60s unread-Gmail poller into the n8n email webhook.
- [x] Added the Sign-in screen, bearer-aware API client, Settings cards (profile, security, WhatsApp, Google, demo, members) and private user menu, keeping Home/Inbox/To-do/Calendar styling intact.
- [x] Preserved `owner_login` across all 11 n8n ingestion nodes and passed the new secrets through .env.example, Compose and GitLab CI. [OPENCODE]

## [1.6.0] - 2026-12-08 🏗️
- [x] Removed Qdrant from Compose, Makefile/docs, environment templates and local runbooks: MongoDB is now the only persistence layer.
- [x] Added `sapient-api`/`api` network aliases for the API on both `proxy` and `sapient`, and pointed the WhatsApp bridge at the n8n `wa-event` webhook in both Compose profiles.
- [x] Added `/internal/directories`, `/internal/classify` and `/internal/persist` FastAPI endpoints with pytest coverage for the n8n pipeline.
- [x] Replaced the thin n8n proxies with three idempotent v2.0 workflows (full ingestion, read API, action/reset API) using direct API URLs and no environment expressions.
- [x] Updated GitLab CI to deactivate legacy `insight` workflows, import/activate the `sapient-ai` workflows and restart n8n. [OPENCODE]

## [1.5.0] - 2026-12-08 🏷️
- [x] Unified the brand across both repositories: `insight` / `SapientAI` / `Sapient.AI` -> `sapient-ai` / `Sapient-AI`.
- [x] Renamed the backend Python package to `sapient_api`, the Compose project to `sapient-ai`, containers/services to `sapient-*`, and environment variables to `SAPIENT_*`.
- [x] Renamed the n8n proxy workflows to `sapient-ai — …` and pointed their fallback URL at `http://sapient-api:8000`.
- [x] Updated frontend brand copy only; visual design, layout, colors and UX are unchanged.
- [x] Added legacy `insight` project teardown in CI so upgrades leave zero stale containers.

## [1.4.0] - 2026-03-16 🏗️
- [x] Added root production Compose stack with Traefik labels, MongoDB, n8n, FastAPI, WhatsApp bridge and nginx frontend.
- [x] Added multi-stage Dockerfiles, Makefile, GitLab CI deploy pipeline and secrets-only root .env.example.
- [x] Added canonical FastAPI service reproducing the published dashboard API, NVIDIA NIM classification and explicit calendar_patch contract.
- [x] Added IMAP/SMTP mail adapter, Baileys bridge HTTP surface and importable n8n proxy workflows.
- [x] Added deterministic demo reset/seed endpoints and frontend API helpers without touching the UI.

## [1.3.0] - 2026-03-15 🌬️
- [x] Added a stable global scheduling dialog for live time events and propagated validated timetable patches to both Home and Calendar.
- [x] Added a global non-time live toast and tuned its position and duration for hackathon visibility.
- [x] Fixed the frontend live-event polling loop so the dialog trigger no longer cancels its own detail fetches before completion.
- [x] Extended demo identity mapping: Sarah Lee now includes `nextgenproject373@gmail.com`, David Brown now includes `kapoivha@gmail.com`, and `kπx-labs` is recognized as an admin alias.
- [x] Upgraded the ingestion workflow so direct WhatsApp messages without explicit receivers can infer canonical staff targets through `inferred_receivers`, while keeping `receivers` as the only final stored contract.
- [x] Aligned the live demo story around a WhatsApp scheduling message for Tim Doe and documented the Vercel deployment path for the frontend.

## [1.2.0] - 2026-03-14 🧭
- [x] Added a dedicated frontend runtime config so live/mock API mode, backend base URL, polling interval, and demo calendar focus can be changed without code spelunking.
- [x] Aligned the imported frontend with the explicit backend `assist.calendar_patch` contract in both types and UI flows.
- [x] Reworked the calendar handoff so Inbox and Home can open the static timetable around the backend-provided meeting event instead of relying on text heuristics.
- [x] Made the Home and Tasks wellbeing widgets dynamic from fetched workload, urgent items, and deadline pressure.
- [x] Preserved a deliberately different static mock mode when `USE_REAL_API=false` so reviewers can visually distinguish mock data from the live Sarah Lee demo.

## [1.1.0] - 2026-03-14 🏗️
- [x] Restructured the repository into a clean monorepo layout with `frontend/` and `backend/` as first-class directories.
- [x] Imported the local frontend codebase into `frontend/` and documented its current screens, API wiring, and demo posture.
- [x] Moved the WhatsApp bridge runtime and auth state under `backend/` so the backend concerns live together.
- [x] Removed temporary handoff clutter from the root, including `sapient-ai.zip` and the stale root `node_modules/`.
- [x] Rewrote the repository documentation into three layers: root overview, frontend README, and backend README.
- [x] Realigned the backend n8n documentation after the monorepo move so all internal links point to the new `backend/n8n/` structure.
- [x] Kept the published API contract explicit, including `assist.calendar_patch`, so the frontend does not need to infer timetable behavior heuristically.

## [1.0.0] - 2026-03-14 📚
- [x] Repository refactor for GitHub handoff: removed the outdated TypeScript-first narrative from the main docs and realigned the project around the shipped n8n-first architecture.
- [x] Archived the original hackathon pitch assets under `archive/hackathon-pitch-assets/` to keep the runtime repository focused on the product.
- [x] Added local workflow blueprints and local copies of the important n8n Code node scripts to make the system reproducible on another n8n instance.
- [x] Added local mirrors for previously inline-only workflow logic: pack nodes, demo input nodes, seed event generator, and document payload.
- [x] Updated `.gitignore` to exclude local traces, runtime auth state, local env files, and runtime volumes.
- [x] Realigned local deployment guidance around `docker-compose.yml`, `.env.n8n.example`, and the final online/offline n8n setup.
- [x] Extended the self-hosted local stack so the full pipeline can be recreated without extra infrastructure work.
- [x] Documented the final API contract: `GET /dashboard/brief`, `GET /dashboard/feed`, `GET /dashboard/event?id=...`, `POST /dashboard/action`.
- [x] Documented the WhatsApp bridge pairing-code flow and runtime session behavior.

## [0.4.0] - 2026-03-13 ⚙️
- [x] Architecture pivot: n8n-first. All AI logic lives in n8n Code nodes. No external application server remains in the runtime path.
- [x] Simplified the backend runtime so the local Node process only serves the WhatsApp bridge.
- [x] Added version-controlled n8n fixtures and initial local Code node exports.
- [x] Added the first WhatsApp-to-n8n bridge based on Baileys pairing flow.

## [0.3.0] - 2026-03-13 🧪
- [x] Temporary TypeScript migration prototype created during the hackathon exploration phase.

## [0.2.0] - 2026-03-13 🏫
- [x] Project reframing around the school communication problem space, the hackathon challenge, and the first stakeholder model.

## [0.1.0] - 2026-03-13 🌱
- [x] Repository initialized with project-level documentation and local setup.
