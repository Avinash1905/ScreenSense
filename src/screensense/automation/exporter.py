"""Portable export archive bundle builder with SHA-256 manifest verification."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import tarfile
from typing import Any, Literal
import zipfile

ArchiveFormat = Literal["zip", "tar.gz"]
MANIFEST_NAME = "manifest.json"
BUNDLE_VERSION = "1.0"


def _normalize_arcname(name: str) -> str:
    clean = name.replace("\\", "/").lstrip("/")
    path = PurePosixPath(clean)
    if not clean or ".." in path.parts or path.is_absolute():
        raise ValueError(f"Unsafe archive entry path: '{name}'")
    return str(path)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class BundleFileEntry:
    """Manifest metadata recorded for each archived artifact."""

    path: str
    size_bytes: int
    sha256: str
    content_type: str = "application/octet-stream"


@dataclass(frozen=True)
class BundleManifest:
    """Self-describing manifest packaged inside every ScreenSense export archive."""

    bundle_id: str
    created_at: str
    version: str
    file_count: int
    total_bytes: int
    files: tuple[BundleFileEntry, ...]
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "bundle_id": self.bundle_id,
            "created_at": self.created_at,
            "file_count": self.file_count,
            "total_bytes": self.total_bytes,
            "metadata": dict(self.metadata),
            "files": [
                {
                    "path": item.path,
                    "size_bytes": item.size_bytes,
                    "sha256": item.sha256,
                    "content_type": item.content_type,
                }
                for item in self.files
            ],
        }


@dataclass(frozen=True)
class BundleVerificationReport:
    """Result of verifying archive checksums against its embedded manifest."""

    valid: bool
    checked_files: int
    mismatched_files: tuple[str, ...] = ()
    missing_files: tuple[str, ...] = ()
    extra_files: tuple[str, ...] = ()


class ExportBundleBuilder:
    """Stages JSON, JSONL, text, and binary artifacts into a verified archive."""

    def __init__(self, bundle_id: str, metadata: Mapping[str, Any] | None = None) -> None:
        if not bundle_id.strip():
            raise ValueError("bundle_id must be non-empty")
        self.bundle_id = bundle_id.strip()
        self.metadata = dict(metadata or {})
        self._entries: dict[str, tuple[bytes, str]] = {}

    def add_bytes(
        self,
        arcname: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> None:
        safe = _normalize_arcname(arcname)
        if safe == MANIFEST_NAME:
            raise ValueError(f"'{MANIFEST_NAME}' is reserved for the bundle manifest")
        self._entries[safe] = (data, content_type)

    def add_text(
        self,
        arcname: str,
        text: str,
        content_type: str = "text/plain; charset=utf-8",
    ) -> None:
        self.add_bytes(arcname, text.encode("utf-8"), content_type=content_type)

    def add_json(self, arcname: str, data: Any, indent: int = 2) -> None:
        serialized = json.dumps(data, indent=indent, sort_keys=True)
        self.add_text(arcname, serialized, content_type="application/json")

    def add_jsonl(self, arcname: str, records: Iterable[Mapping[str, Any]]) -> None:
        lines = [json.dumps(dict(rec), sort_keys=True) for rec in records]
        payload = "\n".join(lines) + ("\n" if lines else "")
        self.add_text(arcname, payload, content_type="application/x-ndjson")

    def build_manifest(self) -> BundleManifest:
        entries: list[BundleFileEntry] = []
        total_bytes = 0
        for path in sorted(self._entries):
            data, content_type = self._entries[path]
            total_bytes += len(data)
            entries.append(
                BundleFileEntry(
                    path=path,
                    size_bytes=len(data),
                    sha256=_sha256_bytes(data),
                    content_type=content_type,
                )
            )
        return BundleManifest(
            bundle_id=self.bundle_id,
            created_at=datetime.now(tz=timezone.utc).isoformat(),
            version=BUNDLE_VERSION,
            file_count=len(entries),
            total_bytes=total_bytes,
            files=tuple(entries),
            metadata=dict(self.metadata),
        )

    def write(self, output_path: str | Path, fmt: ArchiveFormat = "zip") -> BundleManifest:
        """Write staged files and ``manifest.json`` into a ZIP or tar.gz archive."""
        if fmt not in ("zip", "tar.gz"):
            raise ValueError(f"Unsupported archive format: {fmt}")
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        manifest = self.build_manifest()
        manifest_bytes = json.dumps(manifest.to_dict(), indent=2, sort_keys=True).encode("utf-8")

        if fmt == "zip":
            with zipfile.ZipFile(target, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
                for path in sorted(self._entries):
                    zf.writestr(path, self._entries[path][0])
                zf.writestr(MANIFEST_NAME, manifest_bytes)
        else:
            with tarfile.open(target, mode="w:gz") as tf:
                for path in sorted(self._entries):
                    data = self._entries[path][0]
                    info = tarfile.TarInfo(name=path)
                    info.size = len(data)
                    tf.addfile(info, io.BytesIO(data))
                info = tarfile.TarInfo(name=MANIFEST_NAME)
                info.size = len(manifest_bytes)
                tf.addfile(info, io.BytesIO(manifest_bytes))
        return manifest


def _read_archive_contents(archive_path: Path) -> dict[str, bytes]:
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, mode="r") as zf:
            return {
                _normalize_arcname(name): zf.read(name)
                for name in zf.namelist()
                if not name.endswith("/")
            }
    with tarfile.open(archive_path, mode="r:*") as tf:
        contents: dict[str, bytes] = {}
        for member in tf.getmembers():
            if not member.isfile():
                continue
            safe = _normalize_arcname(member.name)
            extracted = tf.extractfile(member)
            if extracted is not None:
                contents[safe] = extracted.read()
        return contents


def verify_bundle(archive_path: str | Path) -> BundleVerificationReport:
    """Verify every archived file against the embedded SHA-256 manifest."""
    contents = _read_archive_contents(Path(archive_path))
    manifest_raw = contents.pop(MANIFEST_NAME, None)
    if manifest_raw is None:
        return BundleVerificationReport(
            valid=False,
            checked_files=0,
            missing_files=(MANIFEST_NAME,),
            extra_files=tuple(sorted(contents)),
        )

    manifest = json.loads(manifest_raw.decode("utf-8"))
    expected = {item["path"]: item["sha256"] for item in manifest.get("files", [])}
    missing = sorted(path for path in expected if path not in contents)
    extra = sorted(path for path in contents if path not in expected)
    mismatched = sorted(
        path
        for path, expected_hash in expected.items()
        if path in contents and _sha256_bytes(contents[path]) != expected_hash
    )
    return BundleVerificationReport(
        valid=not (missing or extra or mismatched),
        checked_files=len(expected),
        mismatched_files=tuple(mismatched),
        missing_files=tuple(missing),
        extra_files=tuple(extra),
    )


def safe_extract_bundle(archive_path: str | Path, destination: str | Path) -> list[Path]:
    """Safely extract verified bundle entries into ``destination``."""
    dest = Path(destination).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    contents = _read_archive_contents(Path(archive_path))
    written: list[Path] = []
    for rel_path, data in sorted(contents.items()):
        target = (dest / rel_path).resolve()
        if not target.is_relative_to(dest):
            raise ValueError(f"Extraction path escapes destination: '{rel_path}'")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        written.append(target)
    return written
