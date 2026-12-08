# Architecture — sapient-ai production stack

## Deployment topology

```text
[ Browser: https://${SAPIENT_FRONTEND_HOST} ]
        |  HTTPS REST (Vite build-time VITE_API_BASE_URL)
        v
[ Traefik HTTPS ] ----> [ sapient-frontend :80  (nginx SPA) ]
        |
        +------------> [ sapient-api :8000 (FastAPI + Baileys supervisor) ]
                              |-- /dashboard/brief|feed|event|action
                              |-- /webhooks/whatsapp|email|ingest
                              |-- /demo/reset|seed
                              |-- /mail/send, /whatsapp/send
                              |
                              +--> [ mongo :27017 ]   school_events / staff_directory / family_directory
                              +--> [ NVIDIA NIM OpenAI-compatible API ]  classification + calendar_patch
                              +--> [ sapient-wa-bridge :3001 ]  Baileys auth state volume
                              +--> [ IMAP / SMTP provider ]  real mail intake + delivery
        |
        +------------> [ sapient-n8n :5678 ]  full multi-node pipeline -> sapient-api /internal/*
```

## Runtime flow

```text
WhatsApp message / inbound email
        -> n8n webhook (/webhook/wa-event or /webhook/email-event)
        -> normalize -> GET /internal/directories (MongoDB staff + families)
        -> enrich (receiver inference + temporal context)
        -> POST /internal/classify -> NVIDIA NIM (heuristic fallback when no key)
        -> validate schema + assist.calendar_patch
        -> IF calendar impact -> POST /internal/persist (both branches)
        -> MongoDB upsert by original_id
        -> GET /dashboard/feed -> frontend Inbox
        -> POST /dashboard/action -> status new -> handled -> archived
```

## Engineering rules

- Secrets live only in the root `.env` (template: `.env.example`). Non-secret
  defaults, model ids and URLs live in `backend/config.jsonc`.
- No absolute developer paths and no personal identifiers in code or configs;
  every hostname, port and credential is environment-driven.
- The frontend's visual design, layout, colors and UX are unchanged; only brand
  copy and `VITE_*` wiring / API client base URL were updated.
- n8n is the orchestration runtime, not a thin proxy: its v2.0 importable
  workflows run normalization, enrichment, classification and validation as real
  nodes and call the canonical FastAPI `/internal/*` contract.
- Workflow HTTP nodes use direct `http://sapient-api:8000` URLs. No
  environment-variable expressions: n8n 2.x blocks them by default.
- MongoDB is the only persistence layer; there is no vector store.
- Demo reset always restores the deterministic seed baseline, never an empty
  database.
