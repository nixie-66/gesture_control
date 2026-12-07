# -*- coding: utf-8 -*-
"""
gesture_engine.py
=================
Temporal logic that turns per-frame gesture names into reliable actions.

Two independent components live here:

``GestureStabilizer``
    A gesture must be seen for a number of consecutive frames **and** for a
    minimum duration before it becomes "stable".  This removes flicker and
    gives the HUD a natural hold-progress value.

``ActionDispatcher``
    Maps stable gestures to actions.  One-shot actions fire once when the
    gesture becomes stable; repeatable actions (volume) fire repeatedly while
    the gesture is held.

Both classes are pure Python and fully unit-tested.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping


@dataclass(frozen=True)
class StabilizerOutput:
    """Result of one :meth:`GestureStabilizer.update` call."""

    stable: str | None              # confirmed gesture, or None
    candidate: str | None           # gesture currently being confirmed
    progress: float                 # 0.0 .. 1.0 hold progress
    just_confirmed: str | None      # set only on the frame it becomes stable


class GestureStabilizer:
    """
    Debounce a stream of gesture names.

    Parameters
    ----------
    stable_frames:
        Number of consecutive identical frames required.
    min_hold_s:
        Minimum wall-clock time the gesture must be held (seconds).
    release_hold_s:
        How long the last stable gesture survives when the hand disappears.
        This avoids a "reset" during a single dropped frame.
    """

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
        # No hand in frame: keep the previous gesture briefly.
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
    """
    Convert stable gesture names into action names.

    ``mapping`` is a ``{gesture: action}`` dictionary.  Actions listed in
    ``repeatable`` keep firing every ``repeat_interval_s`` while their gesture
    stays stable; all other actions fire once per confirmation.
    """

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
