"""Python SDK client for the ScreenSense HTTP API."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

try:  # pragma: no cover - optional dependency
    import httpx

    HTTPX_AVAILABLE = True
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]
    HTTPX_AVAILABLE = False


class ScreenSenseClientError(RuntimeError):
    """Raised when an API request fails or returns an error status."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass
class ScreenSenseClient:
    """HTTP SDK client supporting ``httpx`` with a stdlib ``urllib`` fallback."""

    base_url: str = "http://127.0.0.1:8765"
    api_prefix: str = "/api/v1"
    api_key: Optional[str] = None
    timeout: float = 10.0

    def _headers(self) -> Dict[str, str]:
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        return headers

    def _build_url(self, path: str, params: Optional[Dict[str, Any]] = None) -> str:
        clean_base = self.base_url.rstrip("/")
        clean_path = path if path.startswith("/") else f"/{path}"
        url = f"{clean_base}{clean_path}"
        if params:
            filtered = {k: v for k, v in params.items() if v is not None}
            if filtered:
                url = f"{url}?{urllib.parse.urlencode(filtered)}"
        return url

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = self._build_url(path, params=params)
        headers = self._headers()

        if HTTPX_AVAILABLE and httpx is not None:  # pragma: no cover
            try:
                with httpx.Client(timeout=self.timeout) as client:
                    response = client.request(method, url, headers=headers, json=json_body)
                    if response.status_code >= 400:
                        raise ScreenSenseClientError(
                            f"HTTP {response.status_code}: {response.text}",
                            status_code=response.status_code,
                        )
                    return response.json()
            except httpx.HTTPError as exc:
                raise ScreenSenseClientError(f"Request failed: {exc}") from exc

        data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise ScreenSenseClientError(
                f"HTTP {exc.code}: {detail}", status_code=exc.code
            ) from exc
        except urllib.error.URLError as exc:
            raise ScreenSenseClientError(f"Connection failed: {exc.reason}") from exc

    def health(self) -> Dict[str, Any]:
        return self.request("GET", "/health")

    def timeline(
        self,
        *,
        offset: int = 0,
        limit: int = 50,
        app_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.request(
            "GET",
            f"{self.api_prefix}/timeline",
            params={"offset": offset, "limit": limit, "app_name": app_name},
        )

    def capture_control(
        self,
        action: str,
        *,
        app_name: Optional[str] = None,
        window_title: Optional[str] = None,
        ocr_text: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.request(
            "POST",
            f"{self.api_prefix}/capture/control",
            json_body={
                "action": action,
                "app_name": app_name,
                "window_title": window_title,
                "ocr_text": ocr_text,
            },
        )

    def search(
        self,
        query: str,
        *,
        mode: str = "hybrid",
        limit: int = 20,
        app_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        return self.request(
            "POST",
            f"{self.api_prefix}/search",
            json_body={
                "query": query,
                "mode": mode,
                "limit": limit,
                "app_filter": app_filter,
            },
        )

    def focus(self) -> Dict[str, Any]:
        return self.request("GET", f"{self.api_prefix}/focus")

    def digest(self, date: Optional[str] = None) -> Dict[str, Any]:
        return self.request("GET", f"{self.api_prefix}/digest", params={"date": date})

    def privacy_rules(self) -> Dict[str, Any]:
        return self.request("GET", f"{self.api_prefix}/privacy/rules")

    def audit(self, limit: int = 100) -> Dict[str, Any]:
        return self.request("GET", f"{self.api_prefix}/audit", params={"limit": limit})
