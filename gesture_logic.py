# -*- coding: utf-8 -*-
"""
gesture_logic.py
================
Pure, dependency-free hand-gesture geometry.

This module deliberately imports only the Python standard library so that the
classification rules, temporal smoothing helpers and swipe detector can be
unit-tested without OpenCV, MediaPipe, a camera or a GPU.

MediaPipe Hands returns 21 landmarks per hand:

    0      wrist
    1-4    thumb   (CMC, MCP, IP, TIP)
    5-8    index   (MCP, PIP, DIP, TIP)
    9-12   middle  (MCP, PIP, DIP, TIP)
    13-16  ring    (MCP, PIP, DIP, TIP)
    17-20  pinky   (MCP, PIP, DIP, TIP)

Landmarks may be supplied either as normalised coordinates ``(x, y)`` in
``[0, 1]`` or as pixel coordinates.  When normalised coordinates are used the
caller should pass ``aspect = frame_width / frame_height`` so that angles are
computed in square units; the MediaPipe wrapper in :mod:`gestures` does this
automatically.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from typing import Deque, Mapping, Sequence

Point = tuple[float, float]

# --------------------------------------------------------------------------- #
#  Landmark indices
# --------------------------------------------------------------------------- #
WRIST = 0

THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

FINGER_CHAINS: dict[str, tuple[int, int, int, int]] = {
    "thumb": (THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP),
    "index": (INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP),
    "middle": (MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP),
    "ring": (RING_MCP, RING_PIP, RING_DIP, RING_TIP),
    "pinky": (PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP),
}

MCP_IDS = {
    "thumb": THUMB_MCP,
    "index": INDEX_MCP,
    "middle": MIDDLE_MCP,
    "ring": RING_MCP,
    "pinky": PINKY_MCP,
}
PIP_IDS = {
    "thumb": THUMB_IP,
    "index": INDEX_PIP,
    "middle": MIDDLE_PIP,
    "ring": RING_PIP,
    "pinky": PINKY_PIP,
}
TIP_IDS = {
    "thumb": THUMB_TIP,
    "index": INDEX_TIP,
    "middle": MIDDLE_TIP,
    "ring": RING_TIP,
    "pinky": PINKY_TIP,
}

FOUR_FINGERS = ("index", "middle", "ring", "pinky")

#: MediaPipe hand skeleton connections (pure data, no MediaPipe import needed).
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

#: Every gesture the classifier can emit.
GESTURES = (
    "open_palm",
    "fist",
    "peace",
    "three",
    "pointing",
    "rock",
    "l_shape",
    "thumbs_up",
    "thumbs_down",
    "ok_sign",
    "pinch",
    "unknown",
)

# --------------------------------------------------------------------------- #
#  Small geometry helpers
# --------------------------------------------------------------------------- #
def distance(a: Sequence[float], b: Sequence[float]) -> float:
    """Euclidean distance between two 2D/3D points."""
    return math.sqrt(sum((float(pa) - float(pb)) ** 2 for pa, pb in zip(a, b)))


def _angle(a: Point, b: Point, c: Point) -> float:
    """Angle at vertex ``b`` in degrees (0 = folded back, 180 = straight)."""
    bax, bay = a[0] - b[0], a[1] - b[1]
    bcx, bcy = c[0] - b[0], c[1] - b[1]
    n1 = math.hypot(bax, bay)
    n2 = math.hypot(bcx, bcy)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cosine = (bax * bcx + bay * bcy) / (n1 * n2)
    cosine = max(-1.0, min(1.0, cosine))
    return math.degrees(math.acos(cosine))


def _scale_x(points: Sequence[Sequence[float]], aspect: float) -> list[Point]:
    """Scale x so that normalised x/y coordinates share the same unit."""
    if abs(aspect - 1.0) < 1e-9:
        return [(float(p[0]), float(p[1])) for p in points]
    return [(float(p[0]) * aspect, float(p[1])) for p in points]


def palm_size(points: Sequence[Sequence[float]]) -> float:
    """Reference hand size: wrist -> middle-finger MCP."""
    size = distance(points[WRIST], points[MIDDLE_MCP])
    if size < 1e-6:
        size = distance(points[WRIST], points[INDEX_MCP])
    return max(size, 1e-6)


def palm_center(points: Sequence[Sequence[float]]) -> Point:
    """Stable palm centre (wrist + the four MCP knuckles)."""
    ids = (WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)
    xs = sum(float(points[i][0]) for i in ids) / len(ids)
    ys = sum(float(points[i][1]) for i in ids) / len(ids)
    return xs, ys


def pinch_ratio(points: Sequence[Sequence[float]], aspect: float = 1.0) -> float:
    """Distance between thumb tip and index tip, normalised by palm size."""
    pts = _scale_x(points, aspect)
    return distance(pts[THUMB_TIP], pts[INDEX_TIP]) / palm_size(pts)


# --------------------------------------------------------------------------- #
#  Finger state extraction
# --------------------------------------------------------------------------- #
def finger_states(
    points: Sequence[Sequence[float]],
    aspect: float = 1.0,
    *,
    straight_angle: float = 150.0,
    thumb_angle: float = 105.0,
    thumb_abduction: float = 0.60,
    reach_ratio: float = 1.05,
) -> dict[str, bool]:
    """
    Classify each finger as extended (``True``) or folded (``False``).

    The four long fingers are considered extended when

    * the angle at the PIP joint is close to 180 degrees (the finger is
      straight in the image plane), **and**
    * the fingertip is farther from the wrist than the PIP joint.

    The thumb uses the angle at its IP joint plus an abduction term: the thumb
    tip must sit far enough from the **palm centre** relative to the palm size.
    Measuring against the palm centre (rather than the index knuckle) keeps the
    test stable when the hand is rotated, scaled, or the image is mirrored, and
    it still cleanly rejects a thumb tucked across the fingers.  Unlike a simple
    "tip above knuckle" test, these rules keep working when the hand is rotated
    or the camera is tilted.

    Parameters
    ----------
    aspect:
        ``width / height`` for normalised landmarks.  Use ``1.0`` for pixels.
    """
    pts = _scale_x(points, aspect)
    palm = palm_size(pts)
    states: dict[str, bool] = {}

    for finger in FOUR_FINGERS:
        mcp, pip, _dip, tip = FINGER_CHAINS[finger]
        angle = _angle(pts[mcp], pts[pip], pts[tip])
        tip_reach = distance(pts[tip], pts[WRIST])
        pip_reach = max(distance(pts[pip], pts[WRIST]), 1e-6)
        states[finger] = angle >= straight_angle and tip_reach / pip_reach >= reach_ratio

    cmc, mcp, ip, tip = FINGER_CHAINS["thumb"]
    thumb_angle_value = _angle(pts[mcp], pts[ip], pts[tip])
    abduction = distance(pts[tip], palm_center(pts)) / palm
    states["thumb"] = thumb_angle_value >= thumb_angle and abduction >= thumb_abduction
    return states


def fingers_up(hand: Mapping[str, object] | Sequence[Sequence[float]]) -> dict[str, bool]:
    """Backwards-compatible wrapper returning extended/folded states."""
    points, aspect = _extract(hand)
    return finger_states(points, aspect)


def thumb_extended(hand: Mapping[str, object] | Sequence[Sequence[float]]) -> bool:
    """Backwards-compatible helper: is the thumb clearly extended?"""
    return fingers_up(hand)["thumb"]


def _extract(
    hand: Mapping[str, object] | Sequence[Sequence[float]],
) -> tuple[Sequence[Sequence[float]], float]:
    """Return ``(points, aspect)`` from a hand dict or a raw point sequence."""
    if isinstance(hand, Mapping):
        if hand.get("points_px") is not None:
            return hand["points_px"], 1.0  # type: ignore[return-value]
        return hand.get("points", ()), float(hand.get("aspect", 1.0))  # type: ignore[arg-type]
    return hand, 1.0


# --------------------------------------------------------------------------- #
#  Gesture classification
# --------------------------------------------------------------------------- #
def classify_gesture(
    hand: Mapping[str, object] | Sequence[Sequence[float]],
    aspect: float = 1.0,
    *,
    pinch_threshold: float = 0.32,
) -> str:
    """
    Convert a hand pose into a gesture name.

    Supported gestures
    ------------------
    ``open_palm``   all four long fingers extended
    ``fist``        no finger extended and thumb folded
    ``peace``       index + middle extended
    ``three``       index + middle + ring extended
    ``pointing``    index only
    ``rock``        index + pinky extended
    ``l_shape``     thumb + index extended
    ``thumbs_up``   thumb extended, four fingers folded, thumb points up
    ``thumbs_down`` thumb extended, four fingers folded, thumb points down
    ``ok_sign``     thumb/index tips pinched, middle/ring/pinky extended
    ``pinch``       thumb/index tips pinched with the other fingers folded
    ``unknown``     anything else
    """
    points, detected_aspect = _extract(hand)
    if len(points) < 21:
        return "unknown"
    if aspect == 1.0:
        aspect = detected_aspect

    pts = _scale_x(points, aspect)
    states = finger_states(pts, 1.0)
    four_up = [states[name] for name in FOUR_FINGERS]
    n_up = sum(four_up)
    thumb_up = states["thumb"]
    pinching = pinch_ratio(pts, 1.0) <= pinch_threshold

    # OK sign: pinch plus three straight fingers.
    if pinching and states["middle"] and states["ring"] and states["pinky"]:
        return "ok_sign"

    # Thumb pointing with a closed hand.  Screen-space direction is what the
    # user expects for volume control.
    if thumb_up and n_up == 0 and not pinching:
        thumb_tip = pts[THUMB_TIP]
        thumb_mcp = pts[THUMB_MCP]
        return "thumbs_up" if thumb_tip[1] < thumb_mcp[1] else "thumbs_down"

    if n_up == 4:
        return "open_palm"

    if n_up == 0:
        return "pinch" if pinching else "fist"

    index, middle, ring, pinky = four_up

    if index and middle and not ring and not pinky:
        return "peace"

    if index and middle and ring and not pinky:
        return "three"

    if index and pinky and not middle and not ring:
        return "rock"

    if index and not (middle or ring or pinky):
        return "l_shape" if thumb_up else "pointing"

    if pinching:
        return "pinch"

    return "unknown"


# --------------------------------------------------------------------------- #
#  Swipe detection
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Swipe:
    """A detected horizontal swipe."""

    direction: str          # "left" or "right"
    distance: float         # absolute horizontal displacement, normalised
    duration: float         # seconds


class SwipeDetector:
    """
    Detect fast horizontal palm movements.

    ``update`` should be called with the normalised palm centre and a monotonic
    timestamp.  A swipe is emitted once when the palm travels at least
    ``min_distance`` horizontally inside ``max_duration_s`` while moving mostly
    horizontally.  A short cooldown prevents accidental double triggers.
    """

    def __init__(
        self,
        min_distance: float = 0.18,
        max_duration_s: float = 0.45,
        cooldown_s: float = 0.80,
        axis_ratio: float = 1.60,
        min_span_s: float = 0.05,
        history: int = 64,
    ) -> None:
        if min_distance <= 0:
            raise ValueError("min_distance must be positive")
        self.min_distance = min_distance
        self.max_duration_s = max_duration_s
        self.cooldown_s = cooldown_s
        self.axis_ratio = axis_ratio
        self.min_span_s = min_span_s
        self._samples: Deque[tuple[float, float, float]] = deque(maxlen=history)
        self._last_emit = -1e9

    def reset(self) -> None:
        self._samples.clear()
        self._last_emit = -1e9

    def update(self, x: float, y: float, now: float) -> Swipe | None:
        self._samples.append((now, x, y))
        while self._samples and now - self._samples[0][0] > self.max_duration_s:
            self._samples.popleft()

        if now - self._last_emit < self.cooldown_s:
            return None

        anchor: tuple[float, float, float] | None = None
        for sample in self._samples:
            if now - sample[0] >= self.min_span_s:
                anchor = sample
                break
        if anchor is None:
            return None

        dt = now - anchor[0]
        if dt > self.max_duration_s:
            return None

        dx = x - anchor[1]
        dy = y - anchor[2]
        if abs(dx) < self.min_distance:
            return None
        if abs(dx) < self.axis_ratio * abs(dy):
            return None

        direction = "right" if dx > 0 else "left"
        self._last_emit = now
        self._samples.clear()
        return Swipe(direction=direction, distance=abs(dx), duration=dt)


# --------------------------------------------------------------------------- #
#  Helpers for multi-hand input
# --------------------------------------------------------------------------- #
def select_primary_hand(hands: Sequence[Mapping[str, object]]) -> Mapping[str, object] | None:
    """
    Pick the most useful hand when several are visible.

    The hand with the largest palm wins, which is a cheap proxy for "closest to
    the camera" and avoids switching between a big front hand and a small hand
    in the background.
    """
    if not hands:
        return None

    def area(hand: Mapping[str, object]) -> float:
        points = hand.get("points_px") or hand.get("points") or ()
        if len(points) < 21:  # type: ignore[arg-type]
            return 0.0
        return palm_size(points)  # type: ignore[arg-type]

    return max(hands, key=area)


# --------------------------------------------------------------------------- #
#  Descriptions used by the CLI and README
# --------------------------------------------------------------------------- #
GESTURE_DESCRIPTIONS = {
    "open_palm": "All five fingers spread open",
    "fist": "Closed fist",
    "peace": "Index + middle finger up",
    "three": "Index + middle + ring finger up",
    "pointing": "Index finger only",
    "rock": "Index + pinky up (rock sign)",
    "l_shape": "Thumb + index form an L",
    "thumbs_up": "Thumb up, other fingers closed",
    "thumbs_down": "Thumb down, other fingers closed",
    "ok_sign": "Thumb and index touch, three fingers up",
    "pinch": "Thumb and index pinch together",
    "unknown": "Unrecognised pose",
}
