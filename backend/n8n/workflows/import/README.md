# n8n workflow import set

These JSON files are exportable/importable n8n workflows. The Compose service
imports every `*.json` in this directory at startup and starts n8n afterwards:

```text
n8n import:workflow --input=/import/workflows --separate && n8n start
```

The workflows are thin proxies to the canonical FastAPI service. This keeps a
single source of truth for classification, storage and the `assist.calendar_patch`
contract while preserving the published n8n webhook paths used by the original
deployment and by `wa-bridge.js`.

| Workflow | Webhook paths | Target |
| --- | --- | --- |
| `sapient-ai — Read API proxy v1.0` | `GET /webhook/dashboard/brief`, `/feed`, `/event` | FastAPI read API |
| `sapient-ai — Action API proxy v1.0` | `POST /webhook/dashboard/action`, `/demo/reset` | FastAPI action + reset |
| `sapient-ai — Ingestion proxy v1.0` | `POST /webhook/wa-event`, `/email-event` | FastAPI intake |

Every HTTP Request node uses `{{ $env.SAPIENT_API_URL }}`, injected by Compose
as `http://api:8000`. The full pipeline remains:

```text
WhatsApp / IMAP -> FastAPI inference -> MongoDB -> read API -> frontend action
```

For the original, model-in-n8n workflows, keep the blueprints in `../`; they
document the historical Code nodes and are not required to run the stack.
