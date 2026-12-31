"""Multi-monitor layout geometry mapping and coordinate translation."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from screensense.core.exceptions import MonitorNotFoundError
from screensense.core.models import BoundingBox, MonitorInfo
from screensense.core.utils import bbox_intersection, bbox_union


@dataclass(frozen=True, slots=True)
class LocalCoordinates:
    """Point translated into a specific monitor's local coordinate space."""

    monitor_id: str
    logical_x: int
    logical_y: int
    physical_x: int
    physical_y: int


@dataclass(frozen=True, slots=True)
class MonitorOverlap:
    """Overlap detected between two configured monitors."""

    first_id: str
    second_id: str
    region: BoundingBox


class MonitorLayoutMapper:
    """Maps coordinates and bounding boxes across a multi-monitor virtual desktop."""

    def __init__(self, monitors: Iterable[MonitorInfo]) -> None:
        items = list(monitors)
        if not items:
            raise ValueError("MonitorLayoutMapper requires at least one monitor")
        seen: set[str] = set()
        for mon in items:
            if mon.monitor_id in seen:
                raise ValueError(f"Duplicate monitor_id: {mon.monitor_id!r}")
            seen.add(mon.monitor_id)
        self._monitors: dict[str, MonitorInfo] = {m.monitor_id: m for m in items}
        self._order: tuple[str, ...] = tuple(m.monitor_id for m in items)

    @property
    def monitors(self) -> list[MonitorInfo]:
        """Return monitors in layout order."""
        return [self._monitors[mid] for mid in self._order]

    @property
    def primary_monitor(self) -> MonitorInfo:
        """Return the primary monitor, falling back to the first monitor."""
        for mon in self.monitors:
            if mon.is_primary:
                return mon
        return self._monitors[self._order[0]]

    @property
    def virtual_bounds(self) -> BoundingBox:
        """Compute the smallest bounding box spanning all monitors."""
        bounds = self._monitors[self._order[0]].bounds
        for mid in self._order[1:]:
            bounds = bbox_union(bounds, self._monitors[mid].bounds)
        return bounds

    def get(self, monitor_id: str) -> MonitorInfo:
        """Look up a monitor by identifier or raise MonitorNotFoundError."""
        mon = self._monitors.get(monitor_id)
        if mon is None:
            raise MonitorNotFoundError(
                f"Monitor {monitor_id!r} not found",
                context={"monitor_id": monitor_id, "available": list(self._order)},
            )
        return mon

    def monitor_at_point(self, x: int, y: int) -> MonitorInfo | None:
        """Return the monitor containing global point (x, y), if any."""
        for mon in self.monitors:
            if mon.bounds.contains_point(x, y):
                return mon
        return None

    def global_to_local(self, x: int, y: int, *, monitor_id: str | None = None) -> LocalCoordinates:
        """Translate a global virtual-desktop coordinate into monitor-local space."""
        mon = self.get(monitor_id) if monitor_id is not None else self.monitor_at_point(x, y)
        if mon is None:
            raise MonitorNotFoundError(
                f"No monitor contains point ({x}, {y})",
                context={"x": x, "y": y},
            )
        lx = x - mon.bounds.x
        ly = y - mon.bounds.y
        return LocalCoordinates(
            monitor_id=mon.monitor_id,
            logical_x=lx,
            logical_y=ly,
            physical_x=round(lx * mon.scale_factor),
            physical_y=round(ly * mon.scale_factor),
        )

    def local_to_global(self, monitor_id: str, lx: int, ly: int) -> tuple[int, int]:
        """Translate monitor-local logical coordinates into global virtual-desktop space."""
        mon = self.get(monitor_id)
        return (mon.bounds.x + lx, mon.bounds.y + ly)

    def clip_to_monitor(self, monitor_id: str, global_box: BoundingBox) -> BoundingBox | None:
        """Clip a global bounding box to a monitor and return it in local coordinates."""
        mon = self.get(monitor_id)
        inter = bbox_intersection(global_box, mon.bounds)
        if inter is None:
            return None
        return BoundingBox(
            x=inter.x - mon.bounds.x,
            y=inter.y - mon.bounds.y,
            width=inter.width,
            height=inter.height,
        )

    def intersect_monitors(self, global_box: BoundingBox) -> dict[str, BoundingBox]:
        """Split a global bounding box into monitor-local sub-boxes for each touched display."""
        slices: dict[str, BoundingBox] = {}
        for mon in self.monitors:
            local = self.clip_to_monitor(mon.monitor_id, global_box)
            if local is not None:
                slices[mon.monitor_id] = local
        return slices

    def physical_resolution(self, monitor_id: str) -> tuple[int, int]:
        """Return DPI-scaled physical pixel dimensions for a monitor."""
        mon = self.get(monitor_id)
        return (
            round(mon.bounds.width * mon.scale_factor),
            round(mon.bounds.height * mon.scale_factor),
        )

    def detect_overlaps(self) -> list[MonitorOverlap]:
        """Detect any overlapping display regions across the layout."""
        overlaps: list[MonitorOverlap] = []
        mons = self.monitors
        for i in range(len(mons)):
            for j in range(i + 1, len(mons)):
                inter = bbox_intersection(mons[i].bounds, mons[j].bounds)
                if inter is not None:
                    overlaps.append(
                        MonitorOverlap(
                            first_id=mons[i].monitor_id,
                            second_id=mons[j].monitor_id,
                            region=inter,
                        )
                    )
        return overlaps

    def summarize(self) -> dict[str, object]:
        """Return a summary dictionary of the multi-monitor desktop layout."""
        vb = self.virtual_bounds
        return {
            "count": len(self._monitors),
            "primary_id": self.primary_monitor.monitor_id,
            "virtual_bounds": vb.to_tuple(),
            "overlaps": len(self.detect_overlaps()),
            "monitors": [
                {
                    "id": m.monitor_id,
                    "name": m.name,
                    "bounds": m.bounds.to_tuple(),
                    "scale_factor": m.scale_factor,
                    "is_primary": m.is_primary,
                }
                for m in self.monitors
            ],
        }
