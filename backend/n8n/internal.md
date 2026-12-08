# sapient-ai — Internal Workflow Notes

## Workflow IDs

| Workflow | ID |
|----------|----|
| `sapient-ai — Ingestion v1.0` | `yBh4AiGZZCMmHTIg` |
| `sapient-ai — Read API v1.0` | `VzhY7mO07ROlNdpn` |
| `sapient-ai — Action API v1.0` | `CKI31nMRYztA59at` |
| `sapient-ai — Demo Seed v1.0` | `YYGMK0Nrstykk4Ok` |
| `sapient-ai — Demo Reset v1.0` | `t1Bk12b6l6zRuLot` |

## Important runtime conventions

### Manual-only workflows

These stay manual in hackathon mode:

- `sapient-ai — Ingestion v1.0`
- `sapient-ai — Demo Seed v1.0`
- `sapient-ai — Demo Reset v1.0`

### Published workflows

- `sapient-ai — Read API v1.0`
- `sapient-ai — Action API v1.0`

## Local source mapping

Inline workflow logic is now mirrored under [`nodes/`](nodes/):

- [`nodes/ingestion/pack-staff-directory.js`](nodes/ingestion/pack-staff-directory.js)
- [`nodes/ingestion/pack-family-directory.js`](nodes/ingestion/pack-family-directory.js)
- [`nodes/ingestion/email-json-record.js`](nodes/ingestion/email-json-record.js)
- [`nodes/ingestion/msg-json-record.js`](nodes/ingestion/msg-json-record.js)
- [`nodes/demo-seed/school-events-seed.js`](nodes/demo-seed/school-events-seed.js)
- [`nodes/vector/default-data-loader-document.js`](nodes/vector/default-data-loader-document.js)

### Historical document payload

The shipped v2.0 workflows have no vector branch; this document-shaping snippet
is kept under `nodes/vector/` for provenance only. It shaped one text document like:

```text
School event
Category: <category>
Summary: <summary>
Content: <content>
Sender group: <sender_group>
Sender: <sender_name>
Source: <source_system> / <source_channel>
Receivers: <comma-separated receivers>
Timestamp: <timestamp>
```

with metadata:

- `event_id`
- `sender_group`
- `category`
- `source_system`
- `source_channel`
- `urgent`
- `important`
- `action_required`
- `receivers`
- `timestamp`

## Seed baseline events

The baseline seeded events are:

1. `SEED-EVENT-0001`
   - parent absence report from Jane Doe about Tim Doe
2. `SEED-EVENT-0002`
   - teacher schedule change from Sarah Lee
3. `SEED-EVENT-0003`
   - admin reminder from David Brown
