# -*- coding: utf-8 -*-
"""Tests for configuration loading and the dry-run controller."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from config import AppConfig, DEFAULT_ACTIONS
from controllers import DryRunController, MediaController, create_controller

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ConfigTests(unittest.TestCase):
    def test_defaults(self) -> None:
        config = AppConfig()
        self.assertEqual(config.camera.index, 0)
        self.assertEqual(config.actions["open_palm"], "pause")
        self.assertEqual(config.actions["fist"], "")
        self.assertEqual(config.actions["rock"], "mute")
        self.assertIn("volume_up", config.repeatable_actions)
        self.assertIn("l_shape", config.swipe.gestures)
        self.assertEqual(config.display.window_width, 640)
        config.validate()

    def test_default_actions_are_known_gestures(self) -> None:
        config = AppConfig()
        for gesture in DEFAULT_ACTIONS:
            self.assertIn(gesture, config.actions)

    def test_partial_override_merges_with_defaults(self) -> None:
        config = AppConfig.from_dict(
            {
                "actions": {"open_palm": "mute"},
                "camera": {"index": 2},
                "gestures": {"stable_frames": 8},
            }
        )
        self.assertEqual(config.actions["open_palm"], "mute")
        self.assertEqual(config.actions["peace"], "play")
        self.assertEqual(config.camera.index, 2)
        self.assertEqual(config.gestures.stable_frames, 8)

    def test_example_file_loads(self) -> None:
        config = AppConfig.load(PROJECT_ROOT / "config.example.json")
        self.assertEqual(config.tracking.process_width, 640)
        self.assertEqual(config.swipe.actions["right"], "seek_forward")

    def test_to_dict_is_json_serialisable(self) -> None:
        config = AppConfig()
        encoded = json.dumps(config.to_dict())
        self.assertIn("open_palm", encoded)

    def test_unknown_section_key_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_dict({"camera": {"indx": 0}})

    def test_unknown_root_key_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_dict({"camra": {}})

    def test_unknown_action_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_dict({"actions": {"open_palm": "dance"}})

    def test_invalid_swipe_gestures_type_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_dict({"swipe": {"gestures": "l_shape"}})

    def test_comment_keys_are_ignored(self) -> None:
        config = AppConfig.from_dict({"_comment": "hello", "camera": {"index": 1}})
        self.assertEqual(config.camera.index, 1)


class DryRunControllerTests(unittest.TestCase):
    def test_all_actions_are_recorded(self) -> None:
        controller = DryRunController()
        actions = (
            "play",
            "pause",
            "play_pause",
            "volume_up",
            "volume_down",
            "mute",
            "next_track",
            "previous_track",
            "seek_forward",
            "seek_backward",
        )
        for action in actions:
            getattr(controller, action)()
        self.assertEqual([name for _, name in controller.history], list(actions))

    def test_volume_is_clamped(self) -> None:
        controller = DryRunController()
        for _ in range(30):
            controller.volume_up()
        self.assertEqual(controller.volume, 100)
        for _ in range(40):
            controller.volume_down()
        self.assertEqual(controller.volume, 0)

    def test_status_line(self) -> None:
        controller = DryRunController()
        self.assertEqual(controller.status_line(), "DRY RUN")
        base = MediaController()
        self.assertEqual(base.status_line(), "UNKNOWN")

    def test_factory_dry_run(self) -> None:
        controller, mode = create_controller(dry_run=True)
        self.assertIsInstance(controller, DryRunController)
        self.assertEqual(mode, "dry-run")


class CliOverrideTests(unittest.TestCase):
    def test_default_mode_is_system(self) -> None:
        from gesture_control import build_parser

        args = build_parser().parse_args([])
        self.assertEqual(args.mode, "system")

    def test_fast_preset(self) -> None:
        from gesture_control import _apply_overrides, build_parser

        args = build_parser().parse_args(["--fast"])
        config = AppConfig()
        _apply_overrides(config, args)
        self.assertEqual(config.tracking.process_width, 480)
        self.assertEqual(config.gestures.stable_frames, 3)
        self.assertAlmostEqual(config.gestures.min_hold_s, 0.05)
        config.validate()

    def test_window_size_override(self) -> None:
        from gesture_control import _apply_overrides, build_parser

        args = build_parser().parse_args(["--window-size", "640x480"])
        config = AppConfig()
        _apply_overrides(config, args)
        self.assertEqual(config.display.window_width, 640)
        self.assertEqual(config.display.window_height, 480)
        config.validate()

    def test_explicit_flags_beat_fast_preset(self) -> None:
        from gesture_control import _apply_overrides, build_parser

        args = build_parser().parse_args(["--fast", "--process-width", "800"])
        config = AppConfig()
        _apply_overrides(config, args)
        self.assertEqual(config.tracking.process_width, 800)

if __name__ == "__main__":
    unittest.main()
