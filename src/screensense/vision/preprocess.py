"""Grayscale conversion, contrast adjustment, and Otsu thresholding."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from screensense.core.models import PixelBuffer, PixelFormat
from screensense.vision.base import BaseVisionProcessor, VisionContext


@dataclass(frozen=True, slots=True)
class PreprocessConfig:
    """Parameters controlling frame preprocessing for OCR and layout analysis."""

    contrast_factor: float = 1.2
    stretch_histogram: bool = True
    binarize: bool = True
    invert: bool = False

    def __post_init__(self) -> None:
        if self.contrast_factor <= 0.0:
            raise ValueError("contrast_factor must be positive")


def _clamp_byte(value: float) -> int:
    if value <= 0.0:
        return 0
    if value >= 255.0:
        return 255
    return int(round(value))


def to_grayscale(buffer: PixelBuffer) -> PixelBuffer:
    """Convert an RGB24/RGBA32 PixelBuffer into GRAY8 luminance bytes."""
    if buffer.pixel_format is PixelFormat.GRAY8:
        stride = buffer.stride if buffer.stride is not None else buffer.width
        if stride == buffer.width:
            return buffer
        tight = bytearray()
        for y in range(buffer.height):
            tight.extend(buffer.row_slice(y))
        return PixelBuffer(
            width=buffer.width,
            height=buffer.height,
            pixel_format=PixelFormat.GRAY8,
            data=bytes(tight),
            stride=buffer.width,
        )

    channels = buffer.pixel_format.channels
    stride = buffer.stride if buffer.stride is not None else buffer.width * channels
    data = buffer.data
    out = bytearray(buffer.width * buffer.height)
    pos = 0
    for y in range(buffer.height):
        row_off = y * stride
        for x in range(buffer.width):
            idx = row_off + x * channels
            luma = 0.299 * data[idx] + 0.587 * data[idx + 1] + 0.114 * data[idx + 2]
            out[pos] = _clamp_byte(luma)
            pos += 1
    return PixelBuffer(
        width=buffer.width,
        height=buffer.height,
        pixel_format=PixelFormat.GRAY8,
        data=bytes(out),
        stride=buffer.width,
    )


def compute_histogram(gray: PixelBuffer) -> list[int]:
    """Compute a 256-bin intensity histogram for a GRAY8 buffer."""
    if gray.pixel_format is not PixelFormat.GRAY8:
        raise ValueError("compute_histogram requires a GRAY8 PixelBuffer")
    hist = [0] * 256
    for value in gray.data[: gray.width * gray.height]:
        hist[value] += 1
    return hist


def adjust_contrast(gray: PixelBuffer, factor: float) -> PixelBuffer:
    """Scale pixel intensity around midpoint 128 by the given contrast factor."""
    if gray.pixel_format is not PixelFormat.GRAY8:
        raise ValueError("adjust_contrast requires a GRAY8 PixelBuffer")
    if factor <= 0.0:
        raise ValueError("contrast factor must be positive")
    lut = bytes(_clamp_byte((i - 128) * factor + 128) for i in range(256))
    transformed = gray.data[: gray.width * gray.height].translate(lut)
    return PixelBuffer(
        width=gray.width,
        height=gray.height,
        pixel_format=PixelFormat.GRAY8,
        data=transformed,
        stride=gray.width,
    )


def stretch_histogram(gray: PixelBuffer) -> PixelBuffer:
    """Linearly stretch pixel intensities to span the full [0, 255] dynamic range."""
    if gray.pixel_format is not PixelFormat.GRAY8:
        raise ValueError("stretch_histogram requires a GRAY8 PixelBuffer")
    raw = gray.data[: gray.width * gray.height]
    low = min(raw)
    high = max(raw)
    if high <= low:
        return gray
    scale = 255.0 / (high - low)
    lut = bytes(_clamp_byte((i - low) * scale) for i in range(256))
    return PixelBuffer(
        width=gray.width,
        height=gray.height,
        pixel_format=PixelFormat.GRAY8,
        data=raw.translate(lut),
        stride=gray.width,
    )


def otsu_threshold(gray: PixelBuffer) -> int:
    """Compute the optimal global binarization threshold via Otsu's method."""
    hist = compute_histogram(gray)
    total = gray.width * gray.height
    if total == 0:
        return 128
    sum_all = sum(i * hist[i] for i in range(256))
    sum_bg = 0.0
    weight_bg = 0
    best_variance = -1.0
    best_threshold = 128

    for t in range(256):
        weight_bg += hist[t]
        if weight_bg == 0:
            continue
        weight_fg = total - weight_bg
        if weight_fg == 0:
            break
        sum_bg += t * hist[t]
        mean_bg = sum_bg / weight_bg
        mean_fg = (sum_all - sum_bg) / weight_fg
        diff = mean_bg - mean_fg
        variance = weight_bg * weight_fg * diff * diff
        if variance > best_variance:
            best_variance = variance
            best_threshold = t

    return best_threshold


def apply_threshold(gray: PixelBuffer, threshold: int, *, invert: bool = False) -> PixelBuffer:
    """Binarize a GRAY8 buffer using a global threshold."""
    if gray.pixel_format is not PixelFormat.GRAY8:
        raise ValueError("apply_threshold requires a GRAY8 PixelBuffer")
    if not (0 <= threshold <= 255):
        raise ValueError("threshold must be in [0, 255]")
    high_val, low_val = (0, 255) if invert else (255, 0)
    lut = bytes(high_val if i >= threshold else low_val for i in range(256))
    return PixelBuffer(
        width=gray.width,
        height=gray.height,
        pixel_format=PixelFormat.GRAY8,
        data=gray.data[: gray.width * gray.height].translate(lut),
        stride=gray.width,
    )


def preprocess_buffer(
    buffer: PixelBuffer,
    config: PreprocessConfig | None = None,
) -> tuple[PixelBuffer, int | None]:
    """Run grayscale conversion, optional contrast/stretch, and optional Otsu binarization."""
    cfg = config or PreprocessConfig()
    gray = to_grayscale(buffer)
    if cfg.stretch_histogram:
        gray = stretch_histogram(gray)
    if cfg.contrast_factor != 1.0:
        gray = adjust_contrast(gray, cfg.contrast_factor)
    threshold: int | None = None
    if cfg.binarize:
        threshold = otsu_threshold(gray)
        gray = apply_threshold(gray, threshold, invert=cfg.invert)
    return gray, threshold


class PreprocessProcessor(BaseVisionProcessor[PixelBuffer]):
    """Pipeline step producing a preprocessed GRAY8 image artifact."""

    def __init__(self, config: PreprocessConfig | None = None) -> None:
        super().__init__(name="preprocess")
        self.config = config or PreprocessConfig()

    def _run(self, context: VisionContext) -> tuple[PixelBuffer, dict[str, Any]]:
        processed, threshold = preprocess_buffer(context.frame.pixels, self.config)
        context.set_artifact("preprocessed_gray", processed)
        return processed, {"threshold": threshold, "binarized": self.config.binarize}
