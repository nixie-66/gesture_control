# -*- coding: utf-8 -*-
"""
config.py
=========
Typed application configuration with JSON loading.

The program works out of the box with the defaults below.  Drop a
``config.json`` next to the scripts (or pass ``--config path.json``) to remap
gestures, tune the filters or switch the camera.  See ``config.example.json``
for a complete, commented-by-example file.

Example::

    {
      "actions": {
        "peace": "play",
        "open_palm": "pause",
        "ok_sign": "play_pause",
        "thumbs_up": "volume_up"
      },
      "tracking": {"max_hands": 2, "process_width": 480}
    }
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Mapping

from gesture_logic import GESTURES

# --------------------------------------------------------------------------- #
#  Defaults
# --------------------------------------------------------------------------- #
DEFAULT_ACTIONS: dict[str, str] = {
    "open_palm": "pause",
    "peace": "play",
    "thumbs_up": "volume_up",
    "thumbs_down": "volume_down",
    # Fist is deliberately unmapped: a closed hand is easy to make by accident
    # (and in low light), and an accidental mute is disruptive.  Map it to
    # "mute" in config.json if you want it.
    "fist": "",
    "pointing": "next_track",
    "three": "previous_track",
    "ok_sign": "play_pause",
    "l_shape": "",          # free gesture, used for swipe by default
    "rock": "",
    "pinch": "",
    "unknown": "",
}

DEFAULT_REPEATABLE_ACTIONS = ("volume_up", "volume_down")

#: Actions understood by the bundled controllers.
KNOWN_ACTIONS = (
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


@dataclass
class CameraConfig:
    index: int = 0
    width: int = 1280
    height: int = 720


@dataclass
class TrackingConfig:
    max_hands: int = 1
    model_complexity: int = 0
    min_detection_confidence: float = 0.60
    min_tracking_confidence: float = 0.60
    process_width: int = 640
    mirror: bool = True
    smoothing: bool = True
    smoothing_min_cutoff: float = 1.0
    smoothing_beta: float = 0.02


@dataclass
class GestureConfig:
    stable_frames: int = 5
    min_hold_s: float = 0.12
    repeat_interval_s: float = 0.30
    release_hold_s: float = 0.50
    warmup_s: float = 0.50
    pinch_threshold: float = 0.32


@dataclass
class SwipeConfig:
    enabled: bool = True
    min_distance: float = 0.18
    max_duration_s: float = 0.45
    cooldown_s: float = 0.80
    axis_ratio: float = 1.60
    gestures: tuple[str, ...] = ("l_shape",)
    actions: dict[str, str] = field(
        default_factory=lambda: {
            "left": "seek_backward",
            "right": "seek_forward",
        }
    )


@dataclass
class DisplayConfig:
    show_landmarks: bool = True
    show_fps: bool = True
    show_help: bool = False
    hud: bool = True
    #: Displayed window size. ``0`` means "use the frame size".
    #: ``window_height = 0`` keeps the source aspect ratio.
    #: The default is a deliberately small preview window.
    window_width: int = 640
    window_height: int = 0


@dataclass
class AppConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    tracking: TrackingConfig = field(default_factory=TrackingConfig)
    gestures: GestureConfig = field(default_factory=GestureConfig)
    swipe: SwipeConfig = field(default_factory=SwipeConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    actions: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ACTIONS))
    repeatable_actions: tuple[str, ...] = DEFAULT_REPEATABLE_ACTIONS

    # ------------------------------------------------------------------ #
    #  Construction / serialisation
    # ------------------------------------------------------------------ #
    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "AppConfig":
        if not isinstance(data, Mapping):
            raise ValueError("Configuration root must be a JSON object")

        allowed_root = {
            "camera",
            "tracking",
            "gestures",
            "swipe",
            "actions",
            "repeatable_actions",
            "display",
        }
        unknown_root = {
            key
            for key in data
            if key not in allowed_root and not str(key).startswith("_")
        }
        if unknown_root:
            raise ValueError(
                "Unknown configuration keys: " + ", ".join(sorted(unknown_root))
            )

        camera = CameraConfig(**_section(data, "camera", CameraConfig))
        tracking = TrackingConfig(**_section(data, "tracking", TrackingConfig))
        gestures = GestureConfig(**_section(data, "gestures", GestureConfig))
        display = DisplayConfig(**_section(data, "display", DisplayConfig))

        swipe_data = _section(data, "swipe", SwipeConfig)
        swipe_gestures = swipe_data.get("gestures", ("l_shape",))
        if isinstance(swipe_gestures, str) or not isinstance(
            swipe_gestures, (list, tuple)
        ):
            raise ValueError("swipe.gestures must be a list of gesture names")
        swipe_data["gestures"] = tuple(swipe_gestures)

        swipe_actions = swipe_data.get(
            "actions", {"left": "seek_backward", "right": "seek_forward"}
        )
        if not isinstance(swipe_actions, Mapping):
            raise ValueError("swipe.actions must be an object")
        swipe_data["actions"] = dict(swipe_actions)
        swipe = SwipeConfig(**swipe_data)

        raw_actions = data.get("actions", {})
        if not isinstance(raw_actions, Mapping):
            raise ValueError("actions must be an object of {gesture: action}")
        actions = dict(DEFAULT_ACTIONS)
        actions.update({str(k): str(v) for k, v in raw_actions.items()})

        raw_repeatable = data.get("repeatable_actions", DEFAULT_REPEATABLE_ACTIONS)
        if isinstance(raw_repeatable, str) or not isinstance(
            raw_repeatable, (list, tuple)
        ):
            raise ValueError("repeatable_actions must be a list of action names")
        repeatable = tuple(str(action) for action in raw_repeatable)

        config = cls(
            camera=camera,
            tracking=tracking,
            gestures=gestures,
            swipe=swipe,
            display=display,
            actions=actions,
            repeatable_actions=repeatable,
        )
        config.validate()
        return config

    @classmethod
    def load(cls, path: str | Path) -> "AppConfig":
        path = Path(path)
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"Config file not found: {path}") from exc
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {path}: {exc}") from exc
        return cls.from_dict(data)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["repeatable_actions"] = list(self.repeatable_actions)
        data["swipe"]["gestures"] = list(self.swipe.gestures)
        return data

    def validate(self) -> None:
        """Raise ``ValueError`` for obviously wrong settings."""
        problems: list[str] = []
        if self.camera.index < 0:
            problems.append("camera.index must be >= 0")
        if not 1 <= self.tracking.max_hands <= 4:
            problems.append("tracking.max_hands must be between 1 and 4")
        if self.tracking.process_width != 0 and not (
            160 <= self.tracking.process_width <= 1920
        ):
            problems.append(
                "tracking.process_width must be 0 (disabled) or between 160 and 1920"
            )
        if not 0.0 < self.tracking.min_detection_confidence <= 1.0:
            problems.append("tracking.min_detection_confidence must be in (0, 1]")
        if not 0.0 < self.tracking.min_tracking_confidence <= 1.0:
            problems.append("tracking.min_tracking_confidence must be in (0, 1]")
        if self.gestures.stable_frames < 1:
            problems.append("gestures.stable_frames must be >= 1")
        if self.gestures.repeat_interval_s <= 0:
            problems.append("gestures.repeat_interval_s must be > 0")
        if self.gestures.warmup_s < 0:
            problems.append("gestures.warmup_s must be >= 0")
        if not 0.0 < self.gestures.pinch_threshold < 1.0:
            problems.append("gestures.pinch_threshold must be in (0, 1)")

        if self.display.window_width < 0:
            problems.append("display.window_width must be >= 0")
        if self.display.window_height < 0:
            problems.append("display.window_height must be >= 0")
        if 0 < self.display.window_width < 240:
            problems.append("display.window_width must be 0 or at least 240")
        if 0 < self.display.window_height < 180:
            problems.append("display.window_height must be 0 or at least 180")

        if self.swipe.min_distance <= 0:
            problems.append("swipe.min_distance must be > 0")
        if self.swipe.max_duration_s <= 0:
            problems.append("swipe.max_duration_s must be > 0")
        if self.swipe.cooldown_s < 0:
            problems.append("swipe.cooldown_s must be >= 0")
        if self.swipe.axis_ratio < 1.0:
            problems.append("swipe.axis_ratio must be >= 1")
        for gesture in self.swipe.gestures:
            if gesture not in GESTURES:
                problems.append(f"Unknown swipe gesture: {gesture!r}")

        for gesture, action in self.actions.items():
            if gesture not in GESTURES:
                problems.append(f"Unknown gesture in actions: {gesture!r}")
            if action and action not in KNOWN_ACTIONS:
                problems.append(
                    f"Action {action!r} for gesture {gesture!r} is not supported"
                )
        for action in self.repeatable_actions:
            if action not in KNOWN_ACTIONS:
                problems.append(f"Unknown repeatable action: {action!r}")
        for direction, action in self.swipe.actions.items():
            if direction not in ("left", "right"):
                problems.append(f"Unknown swipe direction: {direction!r}")
            if action not in KNOWN_ACTIONS:
                problems.append(f"Unknown swipe action: {action!r}")

        if problems:
            raise ValueError("Invalid configuration:\n  - " + "\n  - ".join(problems))


def _section(
    data: Mapping[str, Any],
    name: str,
    dataclass_type: type,
) -> dict[str, Any]:
    """Return a validated copy of one config section."""
    raw = data.get(name, {})
    if not isinstance(raw, Mapping):
        raise ValueError(f"Configuration section {name!r} must be an object")
    allowed = set(dataclass_type.__dataclass_fields__)  # type: ignore[attr-defined]
    unknown = set(raw) - allowed
    if unknown:
        raise ValueError(
            f"Unknown keys in section {name!r}: {', '.join(sorted(unknown))}"
        )
    return dict(raw)


def default_config_path() -> Path:
    """``config.json`` next to the program, if it exists."""
    return Path(__file__).resolve().parent / "config.json"


def load_config(path: str | Path) -> AppConfig:
    """Load and validate a JSON configuration file."""
    return AppConfig.load(path)
