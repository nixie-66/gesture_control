# -*- coding: utf-8 -*-
"""Unit tests for the dependency-free gesture geometry."""

from __future__ import annotations

import unittest

from gesture_logic import (
    classify_gesture,
    finger_states,
    palm_center,
    palm_size,
    pinch_ratio,
    select_primary_hand,
)
from tests.synthetic import make_hand, rotate_points, scale_points

CENTER = (0.5, 0.8)


class GestureClassificationTests(unittest.TestCase):
    def assertGesture(self, expected: str, points, aspect: float = 1.0) -> None:
        self.assertEqual(classify_gesture(points, aspect=aspect), expected)

    def test_open_palm(self) -> None:
        self.assertGesture(
            "open_palm",
            make_hand({"index", "middle", "ring", "pinky"}, thumb="side"),
        )

    def test_fist(self) -> None:
        self.assertGesture("fist", make_hand())

    def test_peace(self) -> None:
        self.assertGesture("peace", make_hand({"index", "middle"}))

    def test_three(self) -> None:
        self.assertGesture("three", make_hand({"index", "middle", "ring"}))

    def test_pointing(self) -> None:
        self.assertGesture("pointing", make_hand({"index"}))

    def test_rock(self) -> None:
        self.assertGesture("rock", make_hand({"index", "pinky"}))

    def test_l_shape(self) -> None:
        self.assertGesture("l_shape", make_hand({"index"}, thumb="side"))

    def test_thumbs_up(self) -> None:
        self.assertGesture("thumbs_up", make_hand(set(), thumb="up"))

    def test_thumbs_up_with_bent_thumb(self) -> None:
        # Regression: real thumbs are often bent; the classifier must still
        # recognise them instead of falling back to "fist".
        self.assertGesture("thumbs_up", make_hand(set(), thumb="up_bent"))

    def test_thumbs_up_with_tight_thumb(self) -> None:
        # Regression: in mirrored frames MediaPipe places the thumb closer to
        # the index knuckle, yet it is still an extended thumbs-up.
        self.assertGesture("thumbs_up", make_hand(set(), thumb="up_tight"))

    def test_thumbs_down(self) -> None:
        upright = make_hand(set(), thumb="up")
        upside_down = rotate_points(upright, 180.0, CENTER)
        self.assertGesture("thumbs_down", upside_down)

    def test_ok_sign(self) -> None:
        hand = make_hand({"middle", "ring", "pinky"}, thumb="folded", pinch=True)
        self.assertGesture("ok_sign", hand)

    def test_pinch(self) -> None:
        self.assertGesture("pinch", make_hand(set(), pinch=True))

    def test_unknown_when_two_non_adjacent_fingers(self) -> None:
        # index + ring (without middle) is not mapped to any known gesture
        self.assertGesture("unknown", make_hand({"index", "ring"}))

    def test_rotation_invariance_open_palm(self) -> None:
        hand = make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        for angle in (-45, -20, 20, 45):
            with self.subTest(angle=angle):
                rotated = rotate_points(hand, angle, CENTER)
                self.assertGesture("open_palm", rotated)

    def test_rotation_invariance_peace(self) -> None:
        hand = make_hand({"index", "middle"})
        self.assertGesture("peace", rotate_points(hand, 35, CENTER))
        self.assertGesture("peace", rotate_points(hand, -35, CENTER))

    def test_scale_invariance(self) -> None:
        hand = make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        for factor in (0.4, 0.75, 1.5):
            with self.subTest(factor=factor):
                scaled = scale_points(hand, factor, CENTER)
                self.assertGesture("open_palm", scaled)

    def test_aspect_correction(self) -> None:
        hand = make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        squashed = [(x * 0.5, y) for x, y in hand]
        self.assertGesture("open_palm", squashed, aspect=2.0)


class FingerStateTests(unittest.TestCase):
    def test_open_palm_all_extended(self) -> None:
        states = finger_states(
            make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        )
        self.assertTrue(all(states.values()), states)

    def test_fist_all_folded(self) -> None:
        states = finger_states(make_hand())
        self.assertFalse(any(states.values()), states)

    def test_thumb_up_state(self) -> None:
        states = finger_states(make_hand(set(), thumb="up"))
        self.assertTrue(states["thumb"])
        self.assertFalse(states["index"])

    def test_palm_center_is_inside_hand(self) -> None:
        hand = make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        x, y = palm_center(hand)
        self.assertTrue(0.3 < x < 0.7)
        self.assertTrue(0.6 < y < 0.95)

    def test_palm_size_positive(self) -> None:
        self.assertGreater(palm_size(make_hand()), 0.0)

    def test_pinch_ratio_low_for_pinch(self) -> None:
        self.assertLess(pinch_ratio(make_hand(set(), pinch=True)), 0.1)

    def test_pinch_ratio_high_for_open_palm(self) -> None:
        hand = make_hand({"index", "middle", "ring", "pinky"}, thumb="side")
        self.assertGreater(pinch_ratio(hand), 0.3)


class PrimaryHandTests(unittest.TestCase):
    def test_empty(self) -> None:
        self.assertIsNone(select_primary_hand([]))

    def test_largest_hand_wins(self) -> None:
        small_points = scale_points(make_hand(), 0.6, CENTER)
        large_points = make_hand()
        hands = [
            {"points": small_points, "points_px": small_points, "handedness": "Left"},
            {"points": large_points, "points_px": large_points, "handedness": "Right"},
        ]
        self.assertEqual(select_primary_hand(hands)["handedness"], "Right")


if __name__ == "__main__":
    unittest.main()
