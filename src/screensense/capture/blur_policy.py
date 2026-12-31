"""Sensitive region blur and pixelation policy engine."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from screensense.core.models import BoundingBox, PixelBuffer
from screensense.core.utils import clip_bbox


class BlurMethod(str, Enum):
    """Supported visual obfuscation strategies."""

    SOLID_FILL = "solid_fill"
    PIXELATE = "pixelate"
    BOX_BLUR = "box_blur"


@dataclass(frozen=True, slots=True)
class BlurRegion:
    """Target rectangle paired with a redaction method and strength."""

    bounds: BoundingBox
    method: BlurMethod = BlurMethod.PIXELATE
    strength: int = 8
    label: str = "sensitive"

    def __post_init__(self) -> None:
        if self.strength < 1:
            raise ValueError("BlurRegion strength must be >= 1")


def _solid_fill_region(
    mutable: bytearray,
    width: int,
    stride: int,
    channels: int,
    box: BoundingBox,
    fill_value: int = 24,
) -> None:
    span = bytes([fill_value]) * (box.width * channels)
    for row in range(box.y, box.bottom):
        start = row * stride + box.x * channels
        mutable[start : start + len(span)] = span


def _pixelate_region(
    mutable: bytearray,
    stride: int,
    channels: int,
    box: BoundingBox,
    block_size: int,
) -> None:
    step = max(2, block_size)
    for by in range(box.y, box.bottom, step):
        bh = min(step, box.bottom - by)
        for bx in range(box.x, box.right, step):
            bw = min(step, box.right - bx)
            count = bw * bh
            sums = [0] * channels
            for y in range(by, by + bh):
                row_off = y * stride
                for x in range(bx, bx + bw):
                    idx = row_off + x * channels
                    for c in range(channels):
                        sums[c] += mutable[idx + c]
            avg = bytes(total // count for total in sums)
            fill_row = avg * bw
            for y in range(by, by + bh):
                start = y * stride + bx * channels
                mutable[start : start + bw * channels] = fill_row


def _box_blur_region(
    source: bytes,
    mutable: bytearray,
    stride: int,
    channels: int,
    box: BoundingBox,
    radius: int,
) -> None:
    rad = max(1, min(radius, 12))
    for y in range(box.y, box.bottom):
        y0 = max(box.y, y - rad)
        y1 = min(box.bottom - 1, y + rad)
        for x in range(box.x, box.right):
            x0 = max(box.x, x - rad)
            x1 = min(box.right - 1, x + rad)
            sums = [0] * channels
            count = 0
            for ny in range(y0, y1 + 1):
                row_off = ny * stride
                for nx in range(x0, x1 + 1):
                    idx = row_off + nx * channels
                    for c in range(channels):
                        sums[c] += source[idx + c]
                    count += 1
            dest = y * stride + x * channels
            for c in range(channels):
                mutable[dest + c] = sums[c] // count


def apply_blur_regions(buffer: PixelBuffer, regions: Sequence[BlurRegion]) -> PixelBuffer:
    """Apply configured blur/pixelate/fill operations across sensitive regions."""
    if not regions:
        return buffer
    bounds = BoundingBox(x=0, y=0, width=buffer.width, height=buffer.height)
    channels = buffer.pixel_format.channels
    stride = buffer.stride if buffer.stride is not None else buffer.width * channels
    mutable = bytearray(buffer.data)
    for item in regions:
        clipped = clip_bbox(item.bounds, bounds)
        if clipped is None or clipped.width == 0 or clipped.height == 0:
            continue
        if item.method is BlurMethod.SOLID_FILL:
            _solid_fill_region(mutable, buffer.width, stride, channels, clipped)
        elif item.method is BlurMethod.PIXELATE:
            _pixelate_region(mutable, stride, channels, clipped, item.strength)
        else:
            snapshot = bytes(mutable)
            _box_blur_region(snapshot, mutable, stride, channels, clipped, item.strength)
    return PixelBuffer(
        width=buffer.width,
        height=buffer.height,
        pixel_format=buffer.pixel_format,
        data=bytes(mutable),
        stride=stride,
    )


class BlurPolicyEngine:
    """Maps labeled sensitive categories to concrete BlurMethod parameters."""

    def __init__(
        self,
        *,
        default_method: BlurMethod = BlurMethod.PIXELATE,
        default_strength: int = 8,
    ) -> None:
        self.default_method = default_method
        self.default_strength = max(1, default_strength)
        self._overrides: dict[str, tuple[BlurMethod, int]] = {
            "password": (BlurMethod.SOLID_FILL, 1),
            "secret": (BlurMethod.SOLID_FILL, 1),
            "credit_card": (BlurMethod.SOLID_FILL, 1),
            "email": (BlurMethod.PIXELATE, 6),
            "avatar": (BlurMethod.BOX_BLUR, 4),
        }

    def set_category_policy(self, category: str, method: BlurMethod, strength: int) -> None:
        """Override redaction behavior for a named sensitive category."""
        if strength < 1:
            raise ValueError("strength must be >= 1")
        self._overrides[category.strip().lower()] = (method, strength)

    def build_region(self, bounds: BoundingBox, category: str = "sensitive") -> BlurRegion:
        """Construct a BlurRegion applying the policy for the given category."""
        key = category.strip().lower()
        method, strength = self._overrides.get(key, (self.default_method, self.default_strength))
        return BlurRegion(bounds=bounds, method=method, strength=strength, label=key)

    def redact(self, buffer: PixelBuffer, regions: Sequence[tuple[BoundingBox, str]]) -> PixelBuffer:
        """Apply policy-driven redactions for a list of (bounds, category) pairs."""
        resolved = [self.build_region(box, category) for box, category in regions]
        return apply_blur_regions(buffer, resolved)
