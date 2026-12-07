# -*- coding: utf-8 -*-
"""Synthetic 21-landmark hand poses for unit tests (no camera required)."""

from __future__ import annotations

import math

Point = tuple[float, float]

WRIST: Point = (0.50, 0.92)
MCP_Y = 0.70

FINGER_X = {
    "index": 0.42,
    "middle": 0.48,
    "ring": 0.54,
    "pinky": 0.60,
}

FINGER_START = {
    "index": 5,
    "middle": 9,
    "ring": 13,
    "pinky": 17,
}

# y offsets from the MCP for a straight (extended) finger
EXTENDED_YS = (0.00, 0.12, 0.20, 0.27)
# y offsets for a folded finger (PIP up, DIP/TIP curl back down)
FOLDED_YS = (0.00, 0.08, 0.04, 0.00)

THUMB_POSES: dict[str, tuple[Point, Point, Point, Point]] = {
    "folded": ((0.45, 0.80), (0.41, 0.78), (0.42, 0.73), (0.46, 0.77)),
    "side": ((0.45, 0.80), (0.38, 0.76), (0.31, 0.72), (0.24, 0.68)),
    "up": ((0.46, 0.80), (0.46, 0.70), (0.46, 0.61), (0.46, 0.52)),
    # Real thumbs-up poses are rarely perfectly straight; this covers a thumb
    # bent about 127 degrees at the IP joint (as seen in the sample photo).
    "up_bent": ((0.46, 0.80), (0.46, 0.70), (0.45, 0.61), (0.38, 0.58)),
    # Thumb held up but close to the index knuckle; the tip stays far from the
    # palm centre, so it must still count as extended (regression for mirrored
    # camera frames, where MediaPipe lands the thumb a little lower).
    "up_tight": ((0.46, 0.80), (0.46, 0.70), (0.44, 0.62), (0.46, 0.60)),
}
# Thumb points used when creating a pinched/OK pose.  The tip is moved onto the
# index fingertip after the rest of the hand has been built.
PINCH_THUMB = ((0.45, 0.80), (0.42, 0.76), (0.44, 0.72), (0.42, 0.70))


def make_hand(
    extended: set[str] | frozenset[str] | tuple[str, ...] = (),
    thumb: str = "folded",
    pinch: bool = False,
) -> list[Point]:
    """Create an upright synthetic hand.

    ``extended`` lists which long fingers are straight.  ``thumb`` is one of
    ``folded``, ``side`` or ``up``.  With ``pinch=True`` the thumb tip is placed
    on the index fingertip to create pinch / OK-sign poses.
    """
    extended = set(extended)
    points: list[Point] = [(0.0, 0.0)] * 21
    points[0] = WRIST

    thumb_points = PINCH_THUMB if pinch else THUMB_POSES[thumb]
    for offset, point in enumerate(thumb_points):
        points[1 + offset] = point

    for finger, start in FINGER_START.items():
        x = FINGER_X[finger]
        offsets = EXTENDED_YS if finger in extended else FOLDED_YS
        for offset, y_offset in enumerate(offsets):
            points[start + offset] = (x, MCP_Y - y_offset)

    if pinch:
        index_tip = points[8]
        points[4] = index_tip
        points[3] = (index_tip[0] + 0.02, index_tip[1] + 0.04)

    return points


def rotate_points(points: list[Point], degrees: float, center: Point) -> list[Point]:
    radians = math.radians(degrees)
    cos_a, sin_a = math.cos(radians), math.sin(radians)
    cx, cy = center
    result = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        result.append((dx * cos_a - dy * sin_a + cx, dx * sin_a + dy * cos_a + cy))
    return result


def scale_points(points: list[Point], factor: float, center: Point) -> list[Point]:
    cx, cy = center
    return [((x - cx) * factor + cx, (y - cy) * factor + cy) for x, y in points]
