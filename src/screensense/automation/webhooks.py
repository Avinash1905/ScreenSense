"""HMAC-SHA256 signed webhook notifier with retry and signature verification."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import time
from typing import Any
from urllib import error as urllib_error
from urllib import request as urllib_request

SIGNATURE_HEADER = "X-ScreenSense-Signature"
TIMESTAMP_HEADER = "X-ScreenSense-Timestamp"


def sign_payload(secret: str | bytes, body: bytes, timestamp: int) -> str:
    """Compute a ``v1=<hex>`` HMAC-SHA256 signature over ``timestamp.body``."""
    key = secret.encode("utf-8") if isinstance(secret, str) else secret
    signed_content = f"{timestamp}.".encode("utf-8") + body
    digest = hmac.new(key, signed_content, hashlib.sha256).hexdigest()
    return f"v1={digest}"


def verify_signature(
    secret: str | bytes,
    body: bytes,
    timestamp: int,
    signature: str,
    *,
    max_age_seconds: int = 300,
    now_timestamp: int | None = None,
) -> bool:
    """Verify an HMAC-SHA256 webhook signature and optional timestamp freshness."""
    if not signature or not signature.startswith("v1="):
        return False
    current = int(time.time()) if now_timestamp is None else now_timestamp
    if max_age_seconds > 0 and abs(current - timestamp) > max_age_seconds:
        return False
    expected = sign_payload(secret, body, timestamp)
    return hmac.compare_digest(expected, signature)


@dataclass(frozen=True)
class WebhookTarget:
    """Configured outbound webhook endpoint."""

    target_id: str
    url: str
    secret: str
    headers: dict[str, str] = field(default_factory=dict)
    timeout_seconds: float = 10.0
    max_retries: int = 3
    backoff_seconds: float = 0.5

    def __post_init__(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            raise ValueError("Webhook URL must use http:// or https://")
        if not self.secret:
            raise ValueError("Webhook secret must be non-empty")
        if self.max_retries < 0:
            raise ValueError("max_retries must be non-negative")


@dataclass(frozen=True)
class WebhookDeliveryResult:
    """Summary of delivering a webhook payload to a single target."""

    target_id: str
    url: str
    succeeded: bool
    status_code: int | None
    attempts: int
    signature: str
    timestamp: int
    error: str = ""


TransportFn = Callable[[str, bytes, Mapping[str, str], float], tuple[int, str]]


def default_urllib_transport(
    url: str,
    body: bytes,
    headers: Mapping[str, str],
    timeout_seconds: float,
) -> tuple[int, str]:
    """Send an HTTP POST using stdlib urllib.request."""
    req = urllib_request.Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urllib_request.urlopen(req, timeout=timeout_seconds) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib_error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return int(exc.code), detail


class HMACWebhookNotifier:
    """Signs JSON payloads with HMAC-SHA256 and delivers with exponential retry."""

    def __init__(
        self,
        transport: TransportFn | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.time,
    ) -> None:
        self._transport: TransportFn = transport or default_urllib_transport
        self._sleep = sleep_fn
        self._clock = clock_fn

    def build_request(
        self,
        target: WebhookTarget,
        event_type: str,
        payload: Mapping[str, Any],
        timestamp: int | None = None,
    ) -> tuple[bytes, dict[str, str], str, int]:
        """Serialize payload and attach HMAC signature headers."""
        ts = int(self._clock()) if timestamp is None else timestamp
        envelope = {
            "event_type": event_type,
            "timestamp": ts,
            "data": dict(payload),
        }
        body = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
        signature = sign_payload(target.secret, body, ts)
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "ScreenSense-Webhook/1.0",
            SIGNATURE_HEADER: signature,
            TIMESTAMP_HEADER: str(ts),
            **target.headers,
        }
        return body, headers, signature, ts

    def send(
        self,
        target: WebhookTarget,
        event_type: str,
        payload: Mapping[str, Any],
    ) -> WebhookDeliveryResult:
        """Deliver a signed webhook payload with exponential backoff retries."""
        body, headers, signature, ts = self.build_request(target, event_type, payload)
        last_status: int | None = None
        last_error = ""

        for attempt in range(1, target.max_retries + 2):
            try:
                status, response_text = self._transport(
                    target.url, body, headers, target.timeout_seconds
                )
                last_status = status
                if 200 <= status < 300:
                    return WebhookDeliveryResult(
                        target_id=target.target_id,
                        url=target.url,
                        succeeded=True,
                        status_code=status,
                        attempts=attempt,
                        signature=signature,
                        timestamp=ts,
                    )
                last_error = f"HTTP {status}: {response_text[:200]}"
                retryable = status == 429 or status >= 500
            except Exception as exc:
                last_error = str(exc)
                retryable = True

            if not retryable or attempt > target.max_retries:
                break
            delay = target.backoff_seconds * (2 ** (attempt - 1))
            if delay > 0:
                self._sleep(delay)

        return WebhookDeliveryResult(
            target_id=target.target_id,
            url=target.url,
            succeeded=False,
            status_code=last_status,
            attempts=min(attempt, target.max_retries + 1),
            signature=signature,
            timestamp=ts,
            error=last_error,
        )

    def broadcast(
        self,
        targets: list[WebhookTarget],
        event_type: str,
        payload: Mapping[str, Any],
    ) -> list[WebhookDeliveryResult]:
        """Deliver the same event to multiple webhook targets."""
        return [self.send(target, event_type, payload) for target in targets]
