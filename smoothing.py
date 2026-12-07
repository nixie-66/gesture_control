# -*- coding: utf-8 -*-
"""
smoothing.py
============
Signal filters used to turn noisy MediaPipe landmarks into stable input.

The star of the file is the **One Euro filter** (Casiez, Roussel & Vogel,
CHI 2012).  It adapts its cutoff frequency to the speed of the signal:

* slow movements are smoothed heavily (no jitter), and
* fast movements are smoothed lightly (no visible lag).

This is a large quality improvement over a fixed exponential moving average,
which either lags or jitters depending on the tuning.
"""

from __future__ import annotations

import math
import time
from typing import Sequence


def _alpha(cutoff: float, dt: float) -> float:
    """Smoothing factor for the given cutoff frequency and timestep."""
    if cutoff <= 0.0:
        return 1.0
    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / max(dt, 1e-9))


class LowPassFilter:
    """First-order exponential smoother that remembers its last value."""

    def __init__(self) -> None:
        self._value: float | None = None

    @property
    def value(self) -> float | None:
        return self._value

    def reset(self) -> None:
        self._value = None

    def filter(self, value: float, alpha: float) -> float:
        if self._value is None:
            self._value = value
        else:
            self._value = alpha * value + (1.0 - alpha) * self._value
        return self._value


class OneEuroFilter:
    """
    Adaptive low-pass filter for a single scalar signal.

    Parameters
    ----------
    min_cutoff:
        Cutoff frequency (Hz) when the signal is almost still.  Lower values
        remove more jitter and add more lag.
    beta:
        Speed coefficient.  Higher values reduce lag during fast motion.
    d_cutoff:
        Cutoff frequency for the derivative signal.
    """

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.02,
        d_cutoff: float = 1.0,
    ) -> None:
        if min_cutoff <= 0:
            raise ValueError("min_cutoff must be positive")
        if d_cutoff <= 0:
            raise ValueError("d_cutoff must be positive")
        if beta < 0:
            raise ValueError("beta must be non-negative")
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)

        self._x_filter = LowPassFilter()
        self._dx_filter = LowPassFilter()
        self._last_x: float | None = None
        self._last_t: float | None = None
        self._last_dt = 1.0 / 30.0

    def reset(self) -> None:
        self._x_filter.reset()
        self._dx_filter.reset()
        self._last_x = None
        self._last_t = None
        self._last_dt = 1.0 / 30.0

    def __call__(self, value: float, timestamp: float | None = None) -> float:
        if timestamp is None:
            timestamp = time.monotonic()
        if self._last_t is None:
            dt = 1.0 / 30.0
        else:
            dt = timestamp - self._last_t
            if dt <= 0.0:
                dt = self._last_dt
        self._last_dt = dt
        self._last_t = timestamp

        if self._last_x is None:
            derivative = 0.0
        else:
            derivative = (value - self._last_x) / max(dt, 1e-9)
        self._last_x = value

        edx = self._dx_filter.filter(derivative, _alpha(self.d_cutoff, dt))
        cutoff = self.min_cutoff + self.beta * abs(edx)
        return self._x_filter.filter(value, _alpha(cutoff, dt))


class LandmarkSmoother:
    """
    Apply an independent One Euro filter to every coordinate of every landmark.

    Coordinates may be 2D or 3D; the filter adapts automatically.  Calling
    :meth:`smooth` after a long pause resets the internal state so that the
    hand can reappear anywhere without a long "glide" from its old position.
    """

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.02,
        d_cutoff: float = 1.0,
        reset_gap_s: float = 0.50,
    ) -> None:
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.d_cutoff = d_cutoff
        self.reset_gap_s = reset_gap_s
        self._filters: dict[int, list[OneEuroFilter]] = {}
        self._last_t: float | None = None

    def reset(self) -> None:
        for filters in self._filters.values():
            for f in filters:
                f.reset()
        self._filters.clear()
        self._last_t = None

    def smooth(
        self,
        points: Sequence[Sequence[float]],
        timestamp: float | None = None,
    ) -> list[tuple[float, ...]]:
        if timestamp is None:
            timestamp = time.monotonic()
        if self._last_t is not None and timestamp - self._last_t > self.reset_gap_s:
            self.reset()
        if self._last_t is not None and timestamp <= self._last_t:
            timestamp = self._last_t + 1e-3

        output: list[tuple[float, ...]] = []
        for index, point in enumerate(points):
            filters = self._filters.get(index)
            if filters is None or len(filters) != len(point):
                filters = [
                    OneEuroFilter(self.min_cutoff, self.beta, self.d_cutoff)
                    for _ in range(len(point))
                ]
                self._filters[index] = filters
            output.append(
                tuple(f(float(value), timestamp) for f, value in zip(filters, point))
            )

        self._last_t = timestamp
        return output
