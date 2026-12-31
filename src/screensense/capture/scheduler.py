"""Adaptive capture sampling interval controller."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ActivityLevel(str, Enum):
    """Coarse classification of recent on-screen visual activity."""

    IDLE = "idle"
    LOW = "low"
    NORMAL = "normal"
    BURST = "burst"


@dataclass(frozen=True, slots=True)
class SchedulerConfig:
    """Parameters governing adaptive sampling frequency adjustments."""

    min_fps: float = 0.2
    base_fps: float = 1.0
    max_fps: float = 5.0
    battery_cap_fps: float = 1.0
    idle_backoff_factor: float = 0.75
    burst_ramp_factor: float = 1.5
    idle_change_threshold: float = 0.005
    burst_change_threshold: float = 0.15
    idle_streak_required: int = 3

    def __post_init__(self) -> None:
        if not (0.0 < self.min_fps <= self.base_fps <= self.max_fps):
            raise ValueError("FPS bounds must satisfy 0 < min_fps <= base_fps <= max_fps")
        if self.battery_cap_fps <= 0.0:
            raise ValueError("battery_cap_fps must be positive")
        if not (0.0 < self.idle_backoff_factor < 1.0):
            raise ValueError("idle_backoff_factor must be in (0.0, 1.0)")
        if self.burst_ramp_factor <= 1.0:
            raise ValueError("burst_ramp_factor must be > 1.0")
        if self.idle_streak_required < 1:
            raise ValueError("idle_streak_required must be >= 1")


@dataclass(frozen=True, slots=True)
class SamplingDecision:
    """Recommended sampling rate and sleep interval after observing a frame."""

    target_fps: float
    interval_ms: int
    activity: ActivityLevel
    idle_streak: int
    battery_saver: bool


class AdaptiveSamplingController:
    """Dynamically adjusts capture interval based on screen change ratios and power mode."""

    def __init__(self, config: SchedulerConfig | None = None) -> None:
        self.config = config or SchedulerConfig()
        self._current_fps = self.config.base_fps
        self._idle_streak = 0
        self._battery_saver = False
        self._last_change_ratio = 0.0

    @property
    def current_fps(self) -> float:
        """Current effective frames-per-second target."""
        if self._battery_saver:
            return min(self._current_fps, self.config.battery_cap_fps)
        return self._current_fps

    @property
    def interval_ms(self) -> int:
        """Recommended millisecond sleep interval until the next capture."""
        return max(1, round(1000.0 / self.current_fps))

    def set_battery_saver(self, enabled: bool) -> None:
        """Enable or disable the low-power FPS ceiling."""
        self._battery_saver = enabled

    def classify_activity(self, change_ratio: float, *, had_window_switch: bool = False) -> ActivityLevel:
        """Classify current screen activity from dirty pixel ratio and window events."""
        if had_window_switch or change_ratio >= self.config.burst_change_threshold:
            return ActivityLevel.BURST
        if change_ratio <= self.config.idle_change_threshold:
            return ActivityLevel.IDLE
        if change_ratio < self.config.burst_change_threshold * 0.4:
            return ActivityLevel.LOW
        return ActivityLevel.NORMAL

    def record_observation(
        self,
        change_ratio: float,
        *,
        had_window_switch: bool = False,
        is_duplicate: bool = False,
    ) -> SamplingDecision:
        """Update sampling rate using the latest frame change observation."""
        clamped_ratio = max(0.0, min(1.0, change_ratio))
        self._last_change_ratio = clamped_ratio
        effective_ratio = 0.0 if is_duplicate and not had_window_switch else clamped_ratio
        activity = self.classify_activity(effective_ratio, had_window_switch=had_window_switch)

        if activity is ActivityLevel.IDLE:
            self._idle_streak += 1
            if self._idle_streak >= self.config.idle_streak_required:
                self._current_fps = max(
                    self.config.min_fps,
                    self._current_fps * self.config.idle_backoff_factor,
                )
        elif activity is ActivityLevel.BURST:
            self._idle_streak = 0
            self._current_fps = min(
                self.config.max_fps,
                max(self.config.base_fps, self._current_fps * self.config.burst_ramp_factor),
            )
        elif activity is ActivityLevel.NORMAL:
            self._idle_streak = 0
            self._current_fps = (self._current_fps + self.config.base_fps) / 2.0
        else:
            self._idle_streak = 0
            target = (self.config.min_fps + self.config.base_fps) / 2.0
            self._current_fps = max(self.config.min_fps, (self._current_fps + target) / 2.0)

        return SamplingDecision(
            target_fps=self.current_fps,
            interval_ms=self.interval_ms,
            activity=activity,
            idle_streak=self._idle_streak,
            battery_saver=self._battery_saver,
        )

    def reset(self) -> None:
        """Reset controller back to base FPS and zero idle streak."""
        self._current_fps = self.config.base_fps
        self._idle_streak = 0
        self._last_change_ratio = 0.0
