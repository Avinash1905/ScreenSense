"""FastAPI application factory with stdlib-only fallback container."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from screensense.api.middleware import SlidingWindowRateLimiter, register_middlewares

try:  # pragma: no cover - optional dependency
    from fastapi import FastAPI

    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover - fallback when fastapi is not installed
    FastAPI = None  # type: ignore[assignment,misc]
    FASTAPI_AVAILABLE = False

logger = logging.getLogger("screensense.api.app")

API_VERSION = "0.1.0"
API_PREFIX = "/api/v1"


@dataclass
class AppConfig:
    """Configuration options for the ScreenSense HTTP server."""

    title: str = "ScreenSense API"
    version: str = API_VERSION
    prefix: str = API_PREFIX
    host: str = "127.0.0.1"
    port: int = 8765
    debug: bool = False
    cors_origins: List[str] = field(
        default_factory=lambda: ["http://localhost:5173", "http://127.0.0.1:5173"]
    )
    rate_limit_requests: int = 120
    rate_limit_window_seconds: float = 60.0
    api_key: Optional[str] = None
    retention_days: int = 30
    privacy_paused: bool = False


@dataclass
class ScreenSenseState:
    """In-memory runtime state shared across route handlers."""

    config: AppConfig = field(default_factory=AppConfig)
    started_at: float = field(default_factory=time.time)
    capture_running: bool = False
    privacy_paused: bool = False
    frames: List[Dict[str, Any]] = field(default_factory=list)
    sessions: List[Dict[str, Any]] = field(default_factory=list)
    routines: List[Dict[str, Any]] = field(default_factory=list)
    privacy_rules: List[Dict[str, Any]] = field(default_factory=list)
    audit_log: List[Dict[str, Any]] = field(default_factory=list)
    retention_days: int = 30

    def uptime_seconds(self) -> float:
        return max(0.0, time.time() - self.started_at)

    def health_payload(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "version": self.config.version,
            "uptime_seconds": round(self.uptime_seconds(), 3),
            "capture_running": self.capture_running,
            "privacy_paused": self.privacy_paused,
            "frame_count": len(self.frames),
        }


class FallbackApp:
    """Minimal route registry returned when FastAPI is unavailable."""

    def __init__(self, config: AppConfig, state: ScreenSenseState) -> None:
        self.config = config
        self.state = state
        self.routes: Dict[tuple[str, str], Callable[..., Any]] = {}

    def add_route(self, method: str, path: str, handler: Callable[..., Any]) -> None:
        self.routes[(method.upper(), path)] = handler

    def dispatch(self, method: str, path: str, *args: Any, **kwargs: Any) -> Any:
        handler = self.routes.get((method.upper(), path))
        if handler is None:
            raise KeyError(f"Route not found: {method.upper()} {path}")
        return handler(*args, **kwargs)


def _include_optional_routers(app: Any, state: ScreenSenseState, prefix: str) -> None:
    """Register route modules if present in the workspace."""
    router_specs = [
        ("screensense.api.routes_timeline", "build_router"),
        ("screensense.api.routes_insights", "build_router"),
        ("screensense.api.routes_admin", "build_router"),
    ]
    for module_name, factory_name in router_specs:
        try:
            module = __import__(module_name, fromlist=[factory_name])
            factory = getattr(module, factory_name, None)
            if callable(factory):
                router = factory(state)
                if FASTAPI_AVAILABLE and router is not None and hasattr(app, "include_router"):
                    app.include_router(router, prefix=prefix)
        except ImportError:
            logger.debug("Optional router module %s not installed yet.", module_name)


def create_app(config: Optional[AppConfig] = None, state: Optional[ScreenSenseState] = None) -> Any:
    """Create and configure a ScreenSense API application.

    Returns a :class:`fastapi.FastAPI` instance when ``fastapi`` is installed,
    or a lightweight :class:`FallbackApp` suitable for unit tests and embedded
    inspection when optional dependencies are absent.
    """
    cfg = config or AppConfig()
    runtime = state or ScreenSenseState(
        config=cfg,
        privacy_paused=cfg.privacy_paused,
        retention_days=cfg.retention_days,
    )

    if not FASTAPI_AVAILABLE:
        fallback = FallbackApp(cfg, runtime)
        fallback.add_route("GET", "/health", runtime.health_payload)
        fallback.add_route("GET", f"{cfg.prefix}/health", runtime.health_payload)
        return fallback

    app = FastAPI(
        title=cfg.title,
        version=cfg.version,
        debug=cfg.debug,
        docs_url="/docs",
        redoc_url="/redoc",
    )
    app.state.screensense = runtime

    limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_requests,
        window_seconds=cfg.rate_limit_window_seconds,
    )
    register_middlewares(app, rate_limiter=limiter, cors_origins=cfg.cors_origins)

    @app.get("/health", tags=["system"])
    def health_check() -> Dict[str, Any]:
        return runtime.health_payload()

    @app.get(f"{cfg.prefix}/health", tags=["system"])
    def health_check_v1() -> Dict[str, Any]:
        return runtime.health_payload()

    _include_optional_routers(app, runtime, cfg.prefix)
    return app


def run_server(config: Optional[AppConfig] = None) -> None:
    """Start the HTTP server via ``uvicorn`` if installed."""
    cfg = config or AppConfig()
    try:  # pragma: no cover - optional dependency
        import uvicorn
    except ImportError as exc:
        raise RuntimeError(
            "uvicorn is required to serve ScreenSense over HTTP. "
            "Install with: pip install 'screensense[api]'"
        ) from exc

    app = create_app(cfg)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="debug" if cfg.debug else "info")
