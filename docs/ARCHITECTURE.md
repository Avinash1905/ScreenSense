# ScreenSense Architecture

ScreenSense is a local-first screen memory, focus analytics, and privacy-governed workflow assistant.

## High-Level Data Flow

```text
[Capture Loop] --> [Dedup & Privacy Mask] --> [Vision: Diff / Layout / OCR]
                                                         |
                                                         v
[Frontend UI / CLI / SDK] <--> [FastAPI / API Layer] <--> [Memory & Analytics]
                                       |                   (BM25 / Vector / Focus / Routines)
                                       v
                            [Audit Chain & Retention]
```

## Layers

1. **Capture (`screensense.capture`)**: Bounded ring buffer, perceptual/hash deduplication, and pre-storage block/mask rules.
2. **Vision (`screensense.vision`)**: Frame diffing, layout grouping, and OCR text extraction.
3. **Activity (`screensense.activity`)**: Session segmentation, idle-gap handling, and focus score calculation.
4. **Memory (`screensense.memory`)**: Hybrid lexical (BM25) + trigram/vector search with PII redaction.
5. **Automation (`screensense.automation`)**: Repeated-sequence routine mining, triggers, and DAG execution.
6. **Security (`screensense.security`)**: Role boundaries, privacy rules, retention pruning, and SHA-256 hash-chained audit logs.
7. **API & CLI (`screensense.api`, `screensense.cli`)**: Optional FastAPI application factory with stdlib fallbacks, rate-limiting and security-header middleware, Python SDK client, and argparse CLI.
8. **Frontend (`frontend/`)**: React + TypeScript + Vite dashboard exposing Timeline, Search, Focus, Digest, Routines, and Privacy tabs.

## Optional Dependency Strategy

All server/HTTP extras (`fastapi`, `pydantic`, `httpx`, `uvicorn`) are guarded behind `try`/`except ImportError` blocks so core service functions, schemas, and tests run cleanly in minimal stdlib environments.
