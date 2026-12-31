"""ScreenSense: privacy-first screen capture and visual context engine.

This package provides typed, zero-dependency core primitives, capture scheduling
and privacy controls, vision preprocessing, layout analysis, and OCR parsing.
"""

from __future__ import annotations

from dataclasses import dataclass

__version__ = "0.1.0"
__package_name__ = "screensense"
__all__ = ["PackageInfo", "__package_name__", "__version__", "get_package_info"]


@dataclass(frozen=True, slots=True)
class PackageInfo:
    """Immutable metadata describing the installed ScreenSense package."""

    name: str
    version: str
    min_python: str = "3.10"

    def as_dict(self) -> dict[str, str]:
        """Return package metadata serialized as a plain dictionary."""
        return {
            "name": self.name,
            "version": self.version,
            "min_python": self.min_python,
        }


def get_package_info() -> PackageInfo:
    """Return structured metadata for this ScreenSense release."""
    return PackageInfo(name=__package_name__, version=__version__)
