# ScreenSense API Guide

Base URL: `http://127.0.0.1:8765`
API prefix: `/api/v1`

## Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | Server health, uptime, capture/privacy status, frame count |
| `GET` | `/api/v1/timeline` | Paginated timeline frames (`offset`, `limit`, `app_name`, `since`, `until`) |
| `GET` | `/api/v1/frames/{frame_id}` | Fetch single frame metadata & OCR text |
| `DELETE` | `/api/v1/frames/{frame_id}` | Delete a frame and record an audit entry |
| `POST` | `/api/v1/capture/control` | Control capture lifecycle (`start`, `stop`, `pause`, `resume`, `snapshot`) |
| `POST` | `/api/v1/search` | Search OCR text (`bm25`, `vector`, or `hybrid` mode) |
| `GET` | `/api/v1/focus` | Focus score, active time, deep work minutes, context switches |
| `GET` | `/api/v1/digest` | Daily summary digest (`?date=YYYY-MM-DD`) |
| `GET` | `/api/v1/routines` | List mined routine suggestions |
| `PATCH` | `/api/v1/routines/{routine_id}?enabled=true` | Enable or disable a routine |
| `GET` | `/api/v1/privacy/rules` | List active privacy rules and pause state |
| `POST` | `/api/v1/privacy/rules` | Create or update a privacy rule |
| `DELETE` | `/api/v1/privacy/rules/{rule_id}` | Remove a privacy rule |
| `POST` | `/api/v1/retention` | Update retention policy and optionally purge old frames |
| `GET` | `/api/v1/audit` | Retrieve audit log entries with hash-chain validity flag |

## Response Headers

Every HTTP response includes:

- `X-Request-ID`: Correlation ID echoed from request or generated as UUID4 hex
- `X-Process-Time-Ms`: Handler elapsed latency in milliseconds
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Cache-Control: no-store`

## Python SDK Example

```python
from screensense.api.client import ScreenSenseClient

client = ScreenSenseClient(base_url="http://127.0.0.1:8765")
print(client.health())
print(client.search("FastAPI middleware", mode="hybrid"))
```

## CLI Examples

```bash
screensense serve --host 127.0.0.1 --port 8765
screensense health
screensense timeline --limit 10 --app VSCode
screensense search "digest" --mode hybrid
screensense focus
screensense capture pause
```
