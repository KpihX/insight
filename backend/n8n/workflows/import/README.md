# n8n workflow import set (v2.0)

These three JSON files are exportable/importable n8n workflows with **fixed
top-level IDs**, so re-importing is idempotent instead of creating duplicates.
Compose/CI imports every `*.json` in this directory:

```text
n8n import:workflow --input=/import/workflows --separate
```

| Workflow | Fixed ID | Webhook paths | Target |
| --- | --- | --- | --- |
| `sapient-ai — Full Ingestion Pipeline v2.0` | `sapientAiPipeline01` | `POST /webhook/wa-event`, `/email-event` | `/internal/directories`, `/internal/classify`, `/internal/persist` |
| `sapient-ai — Read API v2.0` | `sapientAiReadApi002` | `GET /webhook/dashboard/brief`, `/feed`, `/event` | `/dashboard/*` |
| `sapient-ai — Action & Reset API v2.0` | `sapientAiActionApi3` | `POST /webhook/dashboard/action`, `/demo/reset` | `/dashboard/action`, `/demo/reset` |

## Ingestion pipeline

```text
POST /webhook/wa-event   -> Normalize WhatsApp --\
                                                  -> Load Directories
POST /webhook/email-event -> Normalize Email ----/
        -> Enrich & Pre-Classify (Code: staff/family matching, receivers, temporal context)
        -> LLM Classifier (NVIDIA NIM) via POST /internal/classify
        -> Parse & Validate Event (Code: schema + assist.calendar_patch)
        -> Calendar Impact (HITL)? (IF on should_render === true)
             true  \
                    -> Persist to MongoDB via POST /internal/persist
             false /
        -> Respond to Webhook (json)
```

Every Code node reads the other trigger branch through a `try/catch`-guarded
`$('Normalize WhatsApp')` / `$('Normalize Email')` lookup, so a single webhook
execution never throws because the other trigger did not run.

## Connection contract

All HTTP Request nodes use the direct literal URL `http://sapient-api:8000`.
There are **zero environment-variable expressions**: n8n 2.x blocks that
expression namespace by default, and the
`api` service is aliased as both `sapient-api` and `api` on the `proxy` and
`sapient` networks so this hostname resolves in local and production Compose.

MongoDB is the only persistence layer. The model blueprints under `../` remain
for provenance; they are not required to run the stack.
