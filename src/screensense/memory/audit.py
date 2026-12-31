"""Tamper-evident SHA-256 hash-chained audit ledger for memory operations."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64


def _canonical_json(data: Mapping[str, Any]) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _compute_record_hash(
    *,
    seq: int,
    timestamp: str,
    actor: str,
    action: str,
    target_id: str,
    outcome: str,
    details: Mapping[str, Any],
    prev_hash: str,
    signing_key: bytes | None = None,
) -> str:
    body = _canonical_json(
        {
            "seq": seq,
            "timestamp": timestamp,
            "actor": actor,
            "action": action,
            "target_id": target_id,
            "outcome": outcome,
            "details": dict(details),
            "prev_hash": prev_hash,
        }
    ).encode("utf-8")
    if signing_key is not None:
        return hmac.new(signing_key, body, hashlib.sha256).hexdigest()
    return hashlib.sha256(body).hexdigest()


@dataclass(frozen=True)
class AuditRecord:
    """Single immutable event linked into the hash chain."""

    seq: int
    timestamp: str
    actor: str
    action: str
    target_id: str
    outcome: str
    details: dict[str, Any]
    prev_hash: str
    record_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "timestamp": self.timestamp,
            "actor": self.actor,
            "action": self.action,
            "target_id": self.target_id,
            "outcome": self.outcome,
            "details": dict(self.details),
            "prev_hash": self.prev_hash,
            "record_hash": self.record_hash,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> AuditRecord:
        return cls(
            seq=int(data["seq"]),
            timestamp=str(data["timestamp"]),
            actor=str(data["actor"]),
            action=str(data["action"]),
            target_id=str(data.get("target_id", "")),
            outcome=str(data.get("outcome", "ok")),
            details=dict(data.get("details", {})),
            prev_hash=str(data["prev_hash"]),
            record_hash=str(data["record_hash"]),
        )


@dataclass(frozen=True)
class ChainVerificationResult:
    """Outcome of verifying hash-chain continuity across the ledger."""

    valid: bool
    checked_count: int
    broken_at_seq: int | None = None
    reason: str = "ok"


class HashChainedAuditLog:
    """Append-only audit log guaranteeing tamper evidence via chained digests."""

    def __init__(self, signing_key: str | bytes | None = None) -> None:
        if isinstance(signing_key, str):
            self._key: bytes | None = signing_key.encode("utf-8")
        else:
            self._key = signing_key
        self._records: list[AuditRecord] = []

    def __len__(self) -> int:
        return len(self._records)

    @property
    def tip_hash(self) -> str:
        """Hash of the latest record, or GENESIS_HASH when empty."""
        return self._records[-1].record_hash if self._records else GENESIS_HASH

    def append(
        self,
        actor: str,
        action: str,
        target_id: str = "",
        outcome: str = "allow",
        details: Mapping[str, Any] | None = None,
        timestamp: datetime | None = None,
    ) -> AuditRecord:
        """Append a signed/hashed event to the chain and return the new record."""
        if not actor.strip():
            raise ValueError("actor must be non-empty")
        if not action.strip():
            raise ValueError("action must be non-empty")

        ts = (timestamp or datetime.now(tz=timezone.utc)).astimezone(timezone.utc).isoformat()
        seq = len(self._records)
        prev_hash = self.tip_hash
        safe_details = dict(details or {})
        digest = _compute_record_hash(
            seq=seq,
            timestamp=ts,
            actor=actor,
            action=action,
            target_id=target_id,
            outcome=outcome,
            details=safe_details,
            prev_hash=prev_hash,
            signing_key=self._key,
        )
        record = AuditRecord(
            seq=seq,
            timestamp=ts,
            actor=actor,
            action=action,
            target_id=target_id,
            outcome=outcome,
            details=safe_details,
            prev_hash=prev_hash,
            record_hash=digest,
        )
        self._records.append(record)
        return record

    def records(self) -> tuple[AuditRecord, ...]:
        """Return an immutable snapshot of all audit records."""
        return tuple(self._records)

    def query(
        self,
        *,
        actor: str | None = None,
        action: str | None = None,
        outcome: str | None = None,
    ) -> list[AuditRecord]:
        """Filter records by actor, action, and/or outcome."""
        return [
            rec
            for rec in self._records
            if (actor is None or rec.actor == actor)
            and (action is None or rec.action == action)
            and (outcome is None or rec.outcome == outcome)
        ]

    def verify(self) -> ChainVerificationResult:
        """Recompute every digest and confirm prev_hash linkage end to end."""
        expected_prev = GENESIS_HASH
        for idx, rec in enumerate(self._records):
            if rec.seq != idx:
                return ChainVerificationResult(
                    valid=False,
                    checked_count=idx,
                    broken_at_seq=rec.seq,
                    reason=f"Sequence mismatch: expected {idx}, found {rec.seq}",
                )
            if rec.prev_hash != expected_prev:
                return ChainVerificationResult(
                    valid=False,
                    checked_count=idx,
                    broken_at_seq=rec.seq,
                    reason="prev_hash does not match preceding record_hash",
                )
            recomputed = _compute_record_hash(
                seq=rec.seq,
                timestamp=rec.timestamp,
                actor=rec.actor,
                action=rec.action,
                target_id=rec.target_id,
                outcome=rec.outcome,
                details=rec.details,
                prev_hash=rec.prev_hash,
                signing_key=self._key,
            )
            if not hmac.compare_digest(recomputed, rec.record_hash):
                return ChainVerificationResult(
                    valid=False,
                    checked_count=idx,
                    broken_at_seq=rec.seq,
                    reason="record_hash mismatch indicates payload tampering",
                )
            expected_prev = rec.record_hash
        return ChainVerificationResult(valid=True, checked_count=len(self._records))

    def save_jsonl(self, path: str | Path) -> None:
        """Write all records as JSON Lines."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(rec.to_dict(), sort_keys=True) for rec in self._records]
        target.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")

    @classmethod
    def load_jsonl(
        cls,
        path: str | Path,
        signing_key: str | bytes | None = None,
    ) -> HashChainedAuditLog:
        """Load records from a JSONL file without discarding tampered entries."""
        log = cls(signing_key=signing_key)
        text = Path(path).read_text(encoding="utf-8")
        for line in text.splitlines():
            line = line.strip()
            if line:
                log._records.append(AuditRecord.from_dict(json.loads(line)))
        return log
