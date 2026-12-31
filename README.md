# ScreenSense

A privacy-first screen activity intelligence platform featuring frame capture models, OCR & UI element extraction, perceptual diffing, app/window timeline tracking, focus & productivity analytics, workflow pattern discovery, FastAPI backend, and React console.

## Module Layout

- `src/screensense/core/` — config, exceptions, domain models, logging, telemetry, registry, resilience, cache, utils
- `src/screensense/capture/` — frame schema, monitor layout, privacy masks, pHash dedup, ring buffer & retention
- `src/screensense/vision/` — grayscale/threshold preprocessing, layout blocks, OCR adapter, UI controls & diffing
- `src/screensense/activity/` — window classifier, app sessions, idle detection, context switches & focus score
- `src/screensense/memory/` — timeline indexing, BM25, vector store, hybrid search, OCR snippet ranking & redaction
- `src/screensense/automation/` — routine miner, macro recorder, trigger rules, digests, alerts & audit chain
- `src/screensense/api/` & `cli.py` — FastAPI app, schemas, REST/SSE routes, SDK client & CLI
- `frontend/` — TypeScript/React activity console
- `tests/`, `infra/`, `.github/workflows/ci.yml`, `docs/`

## Quick Start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

## License

MIT
