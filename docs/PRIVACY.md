# Privacy Operations Runbook

ScreenSense is designed to keep screen-derived data under explicit user control.

## Controls

1. **Emergency Pause**: Call `POST /api/v1/capture/control` with `{"action": "pause"}` or click **Pause Capture** in the Privacy tab. While paused, manual snapshots are also rejected (`409 Conflict`).
2. **Block/Redact Rules**: Add rules scoped to `app`, `title`, or `ocr` with action `block`, `redact`, or `allow`. Example: block `1Password` and `Bitwarden` at the `app` scope.
3. **Frame Deletion**: Remove individual entries via `DELETE /api/v1/frames/{frame_id}`. Every deletion is appended to the SHA-256 hash-chained audit log.
4. **Retention & Purge**: Call `POST /api/v1/retention` with `{"retention_days": 7, "purge_now": true}` to shrink the retention window and immediately drop expired frames.

## Audit Chain Verification

Fetch `GET /api/v1/audit` and verify `"chain_valid": true`. Any mutation to a historical `actor`, `action`, `resource`, `timestamp`, or `prev_hash` field invalidates the chain check.

## Incident Checklist

- Pause capture immediately.
- Verify or add the missing privacy rule.
- Delete affected frames or run a retention purge.
- Confirm `chain_valid` remains `true` on `/api/v1/audit`.
