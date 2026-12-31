"""Command-line entrypoint for ScreenSense."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Callable, Optional, Sequence

from screensense.api.app import AppConfig, run_server
from screensense.api.client import ScreenSenseClient, ScreenSenseClientError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="screensense",
        description="ScreenSense local screen-memory and focus analytics CLI.",
    )
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8765",
        help="Base URL of the running ScreenSense API server.",
    )
    parser.add_argument("--api-key", default=None, help="Optional API key header value.")
    parser.add_argument(
        "--compact", action="store_true", help="Emit single-line JSON output."
    )

    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="Start the ScreenSense HTTP API server.")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--debug", action="store_true")

    sub.add_parser("health", help="Check server health status.")

    tl = sub.add_parser("timeline", help="List captured timeline frames.")
    tl.add_argument("--offset", type=int, default=0)
    tl.add_argument("--limit", type=int, default=20)
    tl.add_argument("--app", dest="app_name", default=None)

    search = sub.add_parser("search", help="Search captured OCR text.")
    search.add_argument("query", help="Search query string.")
    search.add_argument("--mode", choices=["bm25", "vector", "hybrid"], default="hybrid")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument("--app", dest="app_filter", default=None)

    sub.add_parser("focus", help="Display focus score summary.")

    digest = sub.add_parser("digest", help="Generate a daily activity digest.")
    digest.add_argument("--date", default=None, help="ISO date (YYYY-MM-DD).")

    capture = sub.add_parser("capture", help="Control the capture loop.")
    capture.add_argument(
        "action", choices=["start", "stop", "pause", "resume", "snapshot"]
    )
    capture.add_argument("--app", dest="app_name", default=None)
    capture.add_argument("--title", dest="window_title", default=None)
    capture.add_argument("--ocr", dest="ocr_text", default=None)

    return parser


def _print_json(payload: Any, compact: bool) -> None:
    indent = None if compact else 2
    print(json.dumps(payload, indent=indent, sort_keys=False))


def main(
    argv: Optional[Sequence[str]] = None,
    *,
    client_factory: Optional[Callable[[str, Optional[str]], ScreenSenseClient]] = None,
) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "serve":
        cfg = AppConfig(host=args.host, port=args.port, debug=args.debug)
        try:
            run_server(cfg)
            return 0
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2

    factory = client_factory or (
        lambda url, api_key: ScreenSenseClient(base_url=url, api_key=api_key)
    )
    client = factory(args.url, args.api_key)

    try:
        if args.command == "health":
            result = client.health()
        elif args.command == "timeline":
            result = client.timeline(
                offset=args.offset, limit=args.limit, app_name=args.app_name
            )
        elif args.command == "search":
            result = client.search(
                args.query,
                mode=args.mode,
                limit=args.limit,
                app_filter=args.app_filter,
            )
        elif args.command == "focus":
            result = client.focus()
        elif args.command == "digest":
            result = client.digest(date=args.date)
        elif args.command == "capture":
            result = client.capture_control(
                args.action,
                app_name=args.app_name,
                window_title=args.window_title,
                ocr_text=args.ocr_text,
            )
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except ScreenSenseClientError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    _print_json(result, compact=args.compact)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
