"""Perceptual aHash/dHash calculation and frame deduplication."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from screensense.core.models import PixelBuffer, PixelFormat


class PerceptualAlgorithm(str, Enum):
    """Supported perceptual hashing algorithms."""

    AHASH = "ahash"
    DHASH = "dhash"


def _sample_luma_grid(buffer: PixelBuffer, grid_w: int, grid_h: int) -> list[float]:
    """Downsample a PixelBuffer to a grid_w x grid_h luminance array."""
    channels = buffer.pixel_format.channels
    stride = buffer.stride if buffer.stride is not None else buffer.width * channels
    data = buffer.data
    values: list[float] = []
    for gy in range(grid_h):
        sy = min(buffer.height - 1, int((gy + 0.5) * buffer.height / grid_h))
        row_offset = sy * stride
        for gx in range(grid_w):
            sx = min(buffer.width - 1, int((gx + 0.5) * buffer.width / grid_w))
            idx = row_offset + sx * channels
            if buffer.pixel_format is PixelFormat.GRAY8:
                luma = float(data[idx])
            else:
                luma = 0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2]
            values.append(luma)
    return values


def average_hash(buffer: PixelBuffer, hash_size: int = 8) -> int:
    """Compute an average perceptual hash (aHash) as an integer bitmask."""
    if hash_size < 2:
        raise ValueError("hash_size must be >= 2")
    pixels = _sample_luma_grid(buffer, hash_size, hash_size)
    mean = sum(pixels) / len(pixels)
    bits = 0
    for pixel in pixels:
        bits = (bits << 1) | (1 if pixel >= mean else 0)
    return bits


def difference_hash(buffer: PixelBuffer, hash_size: int = 8) -> int:
    """Compute a horizontal gradient difference hash (dHash) as an integer bitmask."""
    if hash_size < 2:
        raise ValueError("hash_size must be >= 2")
    width = hash_size + 1
    pixels = _sample_luma_grid(buffer, width, hash_size)
    bits = 0
    for row in range(hash_size):
        offset = row * width
        for col in range(hash_size):
            bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
    return bits


def hamming_distance(a: int, b: int) -> int:
    """Count differing bits between two non-negative integer hashes."""
    if a < 0 or b < 0:
        raise ValueError("Hashes must be non-negative integers")
    return (a ^ b).bit_count()


def hash_to_hex(value: int, hash_size: int = 8) -> str:
    """Format a perceptual hash as a zero-padded hexadecimal string."""
    hex_chars = (hash_size * hash_size + 3) // 4
    return f"{value:0{hex_chars}x}"


@dataclass(frozen=True, slots=True)
class DedupDecision:
    """Outcome emitted when checking whether a frame is a near-duplicate."""

    is_duplicate: bool
    fingerprint: int
    hex_digest: str
    distance: int | None
    algorithm: PerceptualAlgorithm


class FrameDeduplicator:
    """Stateful perceptual frame deduplicator tracking the last accepted hash per monitor."""

    def __init__(
        self,
        *,
        algorithm: PerceptualAlgorithm = PerceptualAlgorithm.DHASH,
        hash_size: int = 8,
        threshold: int = 4,
    ) -> None:
        if hash_size < 2:
            raise ValueError("hash_size must be >= 2")
        if threshold < 0:
            raise ValueError("threshold must be non-negative")
        self.algorithm = algorithm
        self.hash_size = hash_size
        self.threshold = threshold
        self._last_hashes: dict[str, int] = {}
        self.checked_count = 0
        self.duplicate_count = 0

    def compute(self, buffer: PixelBuffer) -> int:
        """Compute the configured perceptual hash for a frame buffer."""
        if self.algorithm is PerceptualAlgorithm.AHASH:
            return average_hash(buffer, hash_size=self.hash_size)
        return difference_hash(buffer, hash_size=self.hash_size)

    def evaluate(self, monitor_id: str, buffer: PixelBuffer) -> DedupDecision:
        """Evaluate whether a frame should be skipped as a near-duplicate."""
        fingerprint = self.compute(buffer)
        previous = self._last_hashes.get(monitor_id)
        self.checked_count += 1
        if previous is None:
            self._last_hashes[monitor_id] = fingerprint
            return DedupDecision(
                is_duplicate=False,
                fingerprint=fingerprint,
                hex_digest=hash_to_hex(fingerprint, self.hash_size),
                distance=None,
                algorithm=self.algorithm,
            )
        distance = hamming_distance(previous, fingerprint)
        is_dup = distance <= self.threshold
        if is_dup:
            self.duplicate_count += 1
        else:
            self._last_hashes[monitor_id] = fingerprint
        return DedupDecision(
            is_duplicate=is_dup,
            fingerprint=fingerprint,
            hex_digest=hash_to_hex(fingerprint, self.hash_size),
            distance=distance,
            algorithm=self.algorithm,
        )

    def reset(self, monitor_id: str | None = None) -> None:
        """Clear stored hash state for one monitor or all monitors."""
        if monitor_id is None:
            self._last_hashes.clear()
        else:
            self._last_hashes.pop(monitor_id, None)

    @property
    def duplicate_ratio(self) -> float:
        """Fraction of evaluated frames classified as duplicates."""
        return self.duplicate_count / self.checked_count if self.checked_count else 0.0
