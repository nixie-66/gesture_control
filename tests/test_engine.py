# -*- coding: utf-8 -*-
"""Unit tests for smoothing and temporal gesture logic."""

from __future__ import annotations

import unittest

from gesture_engine import ActionDispatcher, GestureStabilizer
from gesture_logic import SwipeDetector
from smoothing import LandmarkSmoother, OneEuroFilter


class GestureStabilizerTests(unittest.TestCase):
    def test_requires_frames_and_hold_time(self) -> None:
        stabilizer = GestureStabilizer(
            stable_frames=3, min_hold_s=0.10, release_hold_s=0.20
        )
        first = stabilizer.update("open_palm", 0.00)
        self.assertIsNone(first.stable)
        self.assertAlmostEqual(first.progress, 0.0)

        second = stabilizer.update("open_palm", 0.05)
        self.assertIsNone(second.stable)
        # count 2/3 = 0.67, time 0.05/0.10 = 0.50 -> min = 0.50
        self.assertAlmostEqual(second.progress, 0.50, places=2)

        third = stabilizer.update("open_palm", 0.10)
        self.assertEqual(third.stable, "open_palm")
        self.assertEqual(third.just_confirmed, "open_palm")
        self.assertAlmostEqual(third.progress, 1.0)

        fourth = stabilizer.update("open_palm", 0.16)
        self.assertEqual(fourth.stable, "open_palm")
        self.assertIsNone(fourth.just_confirmed)

    def test_switches_gesture(self) -> None:
        stabilizer = GestureStabilizer(stable_frames=2, min_hold_s=0.0)
        stabilizer.update("open_palm", 0.0)
        stabilizer.update("open_palm", 0.1)
        result = stabilizer.update("peace", 0.2)
        self.assertEqual(result.stable, "open_palm")  # still the old one
        result = stabilizer.update("peace", 0.3)
        self.assertEqual(result.stable, "peace")
        self.assertEqual(result.just_confirmed, "peace")

    def test_short_dropout_keeps_stable(self) -> None:
        stabilizer = GestureStabilizer(
            stable_frames=1, min_hold_s=0.0, release_hold_s=0.2
        )
        stabilizer.update("fist", 0.0)
        kept = stabilizer.update(None, 0.1)
        self.assertEqual(kept.stable, "fist")
        dropped = stabilizer.update(None, 0.35)
        self.assertIsNone(dropped.stable)

    def test_reset(self) -> None:
        stabilizer = GestureStabilizer(stable_frames=1, min_hold_s=0.0)
        stabilizer.update("fist", 0.0)
        stabilizer.reset()
        self.assertIsNone(stabilizer.stable)
        result = stabilizer.update("fist", 0.0)
        self.assertEqual(result.just_confirmed, "fist")


class ActionDispatcherTests(unittest.TestCase):
    def test_one_shot_action(self) -> None:
        dispatcher = ActionDispatcher({"open_palm": "pause"})
        self.assertEqual(dispatcher.update("open_palm", 0.0), "pause")
        self.assertIsNone(dispatcher.update("open_palm", 0.1))
        self.assertIsNone(dispatcher.update("open_palm", 50.0))

    def test_repeatable_action(self) -> None:
        dispatcher = ActionDispatcher(
            {"thumbs_up": "volume_up"}, {"volume_up"}, repeat_interval_s=0.3
        )
        self.assertEqual(dispatcher.update("thumbs_up", 0.0), "volume_up")
        self.assertIsNone(dispatcher.update("thumbs_up", 0.2))
        self.assertEqual(dispatcher.update("thumbs_up", 0.3), "volume_up")
        self.assertIsNone(dispatcher.update("thumbs_up", 0.5))
        self.assertEqual(dispatcher.update("thumbs_up", 0.61), "volume_up")

    def test_unmapped_gesture_does_not_fire(self) -> None:
        dispatcher = ActionDispatcher({"open_palm": "pause", "rock": ""})
        self.assertIsNone(dispatcher.update("rock", 0.0))
        self.assertIsNone(dispatcher.update("unknown", 0.1))

    def test_reconfirmation_after_release(self) -> None:
        dispatcher = ActionDispatcher({"fist": "mute"})
        self.assertEqual(dispatcher.update("fist", 0.0), "mute")
        dispatcher.update(None, 0.1)
        self.assertEqual(dispatcher.update("fist", 0.2), "mute")

    def test_switching_back_refires(self) -> None:
        dispatcher = ActionDispatcher({"fist": "mute", "peace": "play"})
        self.assertEqual(dispatcher.update("fist", 0.0), "mute")
        self.assertEqual(dispatcher.update("peace", 0.1), "play")
        self.assertEqual(dispatcher.update("fist", 0.2), "mute")


class OneEuroFilterTests(unittest.TestCase):
    def test_constant_signal_converges(self) -> None:
        filter_ = OneEuroFilter(min_cutoff=1.0, beta=0.02)
        output = 0.0
        for i in range(200):
            output = filter_(10.0, timestamp=i / 30.0)
        self.assertAlmostEqual(output, 10.0, places=2)

    def test_step_response_is_bounded(self) -> None:
        filter_ = OneEuroFilter(min_cutoff=1.0, beta=0.0)
        filter_(0.0, timestamp=0.0)
        output = filter_(1.0, timestamp=1.0 / 30.0)
        self.assertGreater(output, 0.0)
        self.assertLess(output, 1.0)
        for i in range(2, 200):
            output = filter_(1.0, timestamp=i / 30.0)
        self.assertGreater(output, 0.95)

    def test_invalid_parameters(self) -> None:
        with self.assertRaises(ValueError):
            OneEuroFilter(min_cutoff=0.0)
        with self.assertRaises(ValueError):
            OneEuroFilter(beta=-1.0)


class LandmarkSmootherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.points = [(0.1 * i, 0.05 * i) for i in range(21)]

    def test_output_shape(self) -> None:
        smoother = LandmarkSmoother()
        result = smoother.smooth(self.points, timestamp=0.0)
        self.assertEqual(len(result), 21)
        self.assertEqual(len(result[0]), 2)

    def test_noise_is_reduced(self) -> None:
        smoother = LandmarkSmoother(min_cutoff=0.5, beta=0.0)
        output = []
        for i in range(120):
            jitter = 0.01 if i % 2 else -0.01
            frame = [(0.5 + jitter, 0.5 - jitter) for _ in range(21)]
            output = smoother.smooth(frame, timestamp=i / 30.0)
        # After many frames the filter sits close to the mean (0.5).
        self.assertAlmostEqual(output[0][0], 0.5, places=2)
        self.assertAlmostEqual(output[0][1], 0.5, places=2)

    def test_reset_after_gap(self) -> None:
        smoother = LandmarkSmoother(reset_gap_s=0.2)
        smoother.smooth(self.points, timestamp=0.0)
        moved = [(x + 0.4, y) for x, y in self.points]
        result = smoother.smooth(moved, timestamp=1.0)
        self.assertAlmostEqual(result[0][0], moved[0][0], places=5)


class SwipeDetectorTests(unittest.TestCase):
    def _feed(self, detector: SwipeDetector, xs, ys, start=0.0, step=0.05):
        events = []
        for i, (x, y) in enumerate(zip(xs, ys)):
            event = detector.update(x, y, start + i * step)
            if event is not None:
                events.append(event)
        return events

    def test_swipe_right(self) -> None:
        detector = SwipeDetector()
        events = self._feed(detector, [0.2, 0.35, 0.5, 0.65, 0.8], [0.5] * 5)
        self.assertEqual([e.direction for e in events], ["right"])

    def test_swipe_left(self) -> None:
        detector = SwipeDetector()
        events = self._feed(detector, [0.8, 0.65, 0.5, 0.35, 0.2], [0.5] * 5)
        self.assertEqual([e.direction for e in events], ["left"])

    def test_slow_motion_is_ignored(self) -> None:
        detector = SwipeDetector()
        xs = [0.1 + 0.015 * i for i in range(40)]
        events = self._feed(detector, xs, [0.5] * 40)
        self.assertEqual(events, [])

    def test_vertical_motion_is_ignored(self) -> None:
        detector = SwipeDetector()
        ys = [0.2 + 0.05 * i for i in range(10)]
        events = self._feed(detector, [0.5] * 10, ys)
        self.assertEqual(events, [])

    def test_cooldown_suppresses_double_trigger(self) -> None:
        detector = SwipeDetector(cooldown_s=0.8)
        first = self._feed(detector, [0.2, 0.5, 0.8], [0.5] * 3, start=0.0)
        self.assertEqual(len(first), 1)
        second = self._feed(detector, [0.8, 0.5, 0.2], [0.5] * 3, start=0.25)
        self.assertEqual(second, [])
        third = self._feed(detector, [0.8, 0.5, 0.2], [0.5] * 3, start=1.2)
        self.assertEqual(len(third), 1)


if __name__ == "__main__":
    unittest.main()
