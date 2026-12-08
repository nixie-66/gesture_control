# -*- coding: utf-8 -*-
"""Temporal logic that turns per-frame gesture names into reliable actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class StabilizerOutput:
    """Result of one :meth:`GestureStabilizer.update` call."""

    stable: str | None
    candidate: str | None
    progress: float
    just_confirmed: str | None


class GestureStabilizer:
    """Debounce a stream of gesture names into stable gestures."""

    def __init__(
        self,
        stable_frames: int = 5,
        min_hold_s: float = 0.12,
        release_hold_s: float = 0.50,
    ) -> None:
        if stable_frames < 1:
            raise ValueError("stable_frames must be >= 1")
        if min_hold_s < 0:
            raise ValueError("min_hold_s must be >= 0")
        if release_hold_s < 0:
            raise ValueError("release_hold_s must be >= 0")
        self.stable_frames = stable_frames
        self.min_hold_s = min_hold_s
        self.release_hold_s = release_hold_s
        self.reset()

    def reset(self) -> None:
        self._candidate: str | None = None
        self._count = 0
        self._since = 0.0
        self._stable: str | None = None
        self._last_seen: float | None = None

    @property
    def stable(self) -> str | None:
        return self._stable

    def update(self, gesture: str | None, now: float) -> StabilizerOutput:
        if gesture is None:
            if (
                self._stable is not None
                and self._last_seen is not None
                and now - self._last_seen <= self.release_hold_s
            ):
                return StabilizerOutput(self._stable, None, 0.0, None)
            self.reset()
            return StabilizerOutput(None, None, 0.0, None)

        if gesture != self._candidate:
            self._candidate = gesture
            self._count = 1
            self._since = now
        else:
            self._count += 1
        self._last_seen = now

        duration = now - self._since
        count_progress = min(1.0, self._count / self.stable_frames)
        if self.min_hold_s > 0.0:
            time_progress = min(1.0, max(0.0, duration) / self.min_hold_s)
        else:
            time_progress = 1.0
        progress = min(count_progress, time_progress)

        confirmed = self._count >= self.stable_frames and duration >= self.min_hold_s
        if not confirmed:
            return StabilizerOutput(self._stable, gesture, progress, None)

        just_confirmed = None
        if self._stable != gesture:
            self._stable = gesture
            just_confirmed = gesture
        return StabilizerOutput(self._stable, gesture, 1.0, just_confirmed)


class ActionDispatcher:
    """Map stable gesture names to controller actions."""

    def __init__(
        self,
        mapping: Mapping[str, str],
        repeatable: Iterable[str] = (),
        repeat_interval_s: float = 0.30,
    ) -> None:
        if repeat_interval_s <= 0:
            raise ValueError("repeat_interval_s must be positive")
        self.mapping = dict(mapping)
        self.repeatable = set(repeatable)
        self.repeat_interval_s = repeat_interval_s
        self._active: str | None = None
        self._last_fire = 0.0

    def reset(self) -> None:
        self._active = None
        self._last_fire = 0.0

    def update(self, stable: str | None, now: float) -> str | None:
        if stable is None:
            self._active = None
            return None

        if stable != self._active:
            self._active = stable
            self._last_fire = now
            return self.mapping.get(stable) or None

        action = self.mapping.get(stable)
        if action and action in self.repeatable:
            if now - self._last_fire >= self.repeat_interval_s:
                self._last_fire = now
                return action
        return None
