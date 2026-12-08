# Architecture — insight production stack

## Deployment topology

```text
[ Browser: https://${INSIGHT_FRONTEND_HOST} ]
        |  HTTPS REST (Vite build-time VITE_API_BASE_URL)
        v
[ Traefik HTTPS ] ----> [ insight-frontend :80  (nginx SPA) ]
        |
        +------------> [ insight-api :8000 (FastAPI + Baileys supervisor) ]
                              |-- /dashboard/brief|feed|event|action
                              |-- /webhooks/whatsapp|email|ingest
                              |-- /demo/reset|seed
                              |-- /mail/send, /whatsapp/send
                              |
                              +--> [ mongo :27017 ]   school_events / staff_directory / family_directory
                              +--> [ qdrant :6333 ]   optional semantic store
                              +--> [ NVIDIA NIM OpenAI-compatible API ]  classification + calendar_patch
                              +--> [ insight-wa-bridge :3001 ]  Baileys auth state volume
                              +--> [ IMAP / SMTP provider ]  real mail intake + delivery
        |
        +------------> [ insight-n8n :5678 ]  auto-imported proxy workflows -> insight-api
```

## Runtime flow

```text
WhatsApp message / inbound email / portal webhook
        -> normalize -> enrich (staff + family directories)
        -> NVIDIA NIM classification (heuristic fallback when no key)
        -> finalize (receivers, category, assist.calendar_patch)
        -> MongoDB upsert by original_id
        -> GET /dashboard/feed -> frontend Inbox
        -> POST /dashboard/action -> status new -> handled -> archived
```

## Engineering rules

- Secrets live only in the root `.env` (template: `.env.example`). Non-secret
  defaults, model ids and URLs live in `backend/config.jsonc`.
- No absolute developer paths and no personal identifiers in code or configs;
  every hostname, port and credential is environment-driven.
- The frontend UI is untouched: only `VITE_*` wiring and the API client base URL
  changed. Visual design, copy and user experience are unchanged.
- n8n remains in the stack as an orchestration surface. Its importable workflows
  proxy the canonical FastAPI contract so either entry point yields identical data.
- Demo reset always restores the deterministic seed baseline, never an empty
  database.
