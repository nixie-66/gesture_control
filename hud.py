# -*- coding: utf-8 -*-
"""
hud.py
======
Heads-up display for the gesture controller.

The HUD is drawn on top of the camera frame and shows:

* the gesture currently being confirmed and its hold progress,
* the stable gesture and the last action (with a fading toast),
* player state, simulated volume and FPS,
* the active mode / back end and the number of visible hands,
* a keyboard help panel and a debug line when enabled.

Only OpenCV is required.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import cv2

FONT = cv2.FONT_HERSHEY_SIMPLEX

# BGR palette
WHITE = (245, 245, 245)
GRAY = (170, 170, 170)
DARK = (18, 18, 18)
GREEN = (80, 230, 120)
YELLOW = (0, 215, 255)
ORANGE = (60, 165, 255)
RED = (80, 80, 255)
CYAN = (230, 220, 70)
BLUE = (255, 160, 80)


@dataclass
class HUDState:
    """All values the HUD needs for one frame."""

    gesture: Optional[str] = None
    stable: Optional[str] = None
    candidate: Optional[str] = None
    progress: float = 0.0
    action: Optional[str] = None
    action_age: float = 99.0
    swipe: Optional[str] = None
    swipe_age: float = 99.0
    fps: float = 0.0
    mode: str = "internal"
    hands: int = 0
    help_visible: bool = False
    debug: bool = False
    paused: bool = False


def _text(
    frame,
    text: str,
    origin: tuple[int, int],
    scale: float,
    color: tuple[int, int, int] = WHITE,
    thickness: int = 1,
) -> None:
    cv2.putText(frame, text, origin, FONT, scale, color, thickness, cv2.LINE_AA)


def _action_color(action: str | None) -> tuple[int, int, int]:
    if not action:
        return GRAY
    if action.startswith("volume"):
        return YELLOW
    if action in ("play", "play_pause"):
        return GREEN
    if action == "pause":
        return ORANGE
    if action == "mute":
        return RED
    if action.startswith("seek"):
        return CYAN
    if action in ("next_track", "previous_track"):
        return BLUE
    return WHITE


def _panel(
    canvas,
    x: int,
    y: int,
    width: int,
    height: int,
    alpha: float = 0.62,
    color: tuple[int, int, int] = (8, 8, 8),
) -> None:
    """Draw a translucent panel on ``canvas`` (an overlay copy)."""
    cv2.rectangle(canvas, (x, y), (x + width, y + height), color, -1)
    cv2.rectangle(canvas, (x, y), (x + width, y + height), (70, 70, 70), 1)


class HUD:
    """Stateless renderer (all per-frame data lives in :class:`HUDState`)."""

    def __init__(self, title: str = "GESTURE CONTROL") -> None:
        self.title = title

    def draw(self, frame, state: HUDState, controller: Any) -> Any:
        height, width = frame.shape[:2]
        scale = max(0.70, min(1.35, width / 1000.0))

        overlay = frame.copy()
        panel_w = int(360 * scale)
        panel_h = int(244 * scale)
        # Keep the panel on screen even for tiny frames.
        panel_w = min(panel_w, width - 24)
        panel_h = min(panel_h, height - 24)
        x0, y0 = 12, 12

        _panel(overlay, x0, y0, panel_w, panel_h)

        # Right-hand status chip (or below the panel on narrow frames).
        chip_w = int(198 * scale)
        chip_h = int(64 * scale)
        chip_x = width - chip_w - 12
        chip_y = 12
        if chip_x < x0 + panel_w + 10:
            chip_x = x0
            chip_y = y0 + panel_h + 8
        chip_visible = chip_x + chip_w <= width and chip_y + chip_h <= height
        if chip_visible:
            _panel(overlay, chip_x, chip_y, chip_w, chip_h, alpha=0.55)

        # Help panel.
        if state.help_visible:
            help_w = int(300 * scale)
            help_h = int(148 * scale)
            _panel(overlay, 12, height - help_h - 12, help_w, help_h, alpha=0.72)

        # Blend all panels in one pass.
        cv2.addWeighted(overlay, 0.72, frame, 0.28, 0, frame)

        # ------------------------------------------------------------------ #
        #  Main panel
        # ------------------------------------------------------------------ #
        pad = int(14 * scale)
        left = x0 + pad
        y = y0 + int(24 * scale)
        _text(frame, self.title, (left, y), 0.44 * scale, GRAY, 1)

        stable = state.stable or "—"
        gesture_color = GREEN if state.stable else GRAY
        y += int(30 * scale)
        _text(frame, "GESTURE", (left, y), 0.38 * scale, GRAY, 1)
        _text(frame, stable.upper().replace("_", " "), (left, y + int(22 * scale)),
              0.72 * scale, gesture_color, 2)

        # Hold progress bar.
        bar_x = left
        bar_y = y + int(32 * scale)
        bar_w = panel_w - 2 * pad
        bar_h = max(4, int(5 * scale))
        cv2.rectangle(frame, (bar_x, bar_y), (bar_x + bar_w, bar_y + bar_h),
                      (55, 55, 55), -1)
        progress = max(0.0, min(1.0, state.progress))
        cv2.rectangle(frame, (bar_x, bar_y),
                      (bar_x + int(bar_w * progress), bar_y + bar_h),
                      YELLOW if progress < 1.0 else GREEN, -1)

        # Action + player state.
        y = bar_y + int(28 * scale)
        action = state.action or "-"
        _text(frame, "ACTION", (left, y), 0.38 * scale, GRAY, 1)
        _text(frame, action.upper().replace("_", " "), (left, y + int(21 * scale)),
              0.62 * scale, _action_color(state.action), 2)

        y += int(50 * scale)
        status = controller.status_line() if controller is not None else "UNKNOWN"
        _text(frame, "PLAYER", (left, y), 0.38 * scale, GRAY, 1)
        _text(frame, status, (left + int(82 * scale), y), 0.48 * scale, WHITE, 1)

        # Volume bar.
        y += int(30 * scale)
        _text(frame, "VOLUME", (left, y), 0.38 * scale, GRAY, 1)
        vol = 0 if getattr(controller, "muted", False) else int(
            getattr(controller, "volume", 0)
        )
        vol_x = left + int(78 * scale)
        vol_w = panel_w - (vol_x - x0) - int(58 * scale)
        vol_h = max(6, int(8 * scale))
        cv2.rectangle(frame, (vol_x, y - vol_h + 2), (vol_x + vol_w, y + 2),
                      (60, 60, 60), -1)
        cv2.rectangle(frame, (vol_x, y - vol_h + 2),
                      (vol_x + int(vol_w * vol / 100.0), y + 2), YELLOW, -1)
        vol_label = "MUTED" if getattr(controller, "muted", False) else f"{vol}%"
        _text(frame, vol_label, (vol_x + vol_w + int(8 * scale), y),
              0.40 * scale, WHITE, 1)

        # Footer line.
        y += int(28 * scale)
        footer = f"{state.fps:4.1f} FPS   mode:{state.mode}   hands:{state.hands}"
        _text(frame, footer, (left, y), 0.36 * scale, GRAY, 1)
        if state.debug:
            _text(
                frame,
                f"candidate:{state.candidate or '-'}  progress:{state.progress:.2f}",
                (left, y + int(17 * scale)),
                0.34 * scale,
                CYAN,
                1,
            )

        # ------------------------------------------------------------------ #
        #  Status chip
        # ------------------------------------------------------------------ #
        cx = chip_x + int(12 * scale)
        cy = chip_y + int(22 * scale)
        if chip_visible:
            _text(frame, "CONTROL", (cx, cy), 0.36 * scale, GRAY, 1)
            _text(frame, f"mode: {state.mode}", (cx, cy + int(18 * scale)),
                  0.42 * scale, WHITE, 1)
            _text(frame, f"hands: {state.hands}", (cx, cy + int(35 * scale)),
                  0.42 * scale, WHITE, 1)

        # ------------------------------------------------------------------ #
        #  Swipe indicator
        # ------------------------------------------------------------------ #
        if state.swipe and state.swipe_age < 1.2:
            label = f"SWIPE {state.swipe.upper()}"
            size, _ = cv2.getTextSize(label, FONT, 0.62 * scale, 2)
            tx = (width - size[0]) // 2
            ty = int(82 * scale)
            _text(frame, label, (tx, ty), 0.62 * scale, CYAN, 2)

        # ------------------------------------------------------------------ #
        #  Action toast
        # ------------------------------------------------------------------ #
        if state.action and state.action_age < 1.8:
            self._draw_toast(frame, state, scale)

        # ------------------------------------------------------------------ #
        #  Help
        # ------------------------------------------------------------------ #
        if state.help_visible:
            self._draw_help(frame, height, scale)

        return frame

    # ------------------------------------------------------------------ #
    def _draw_toast(self, frame, state: HUDState, scale: float) -> None:
        height, width = frame.shape[:2]
        label = (state.action or "").upper().replace("_", " ")
        if not label:
            return
        alpha = max(0.0, 1.0 - state.action_age / 1.8)
        if alpha < 0.06:
            return
        font_scale = 0.9 * scale
        thickness = max(2, int(2 * scale))
        size, baseline = cv2.getTextSize(label, FONT, font_scale, thickness)
        box_w = size[0] + int(46 * scale)
        box_h = size[1] + baseline + int(26 * scale)
        x = (width - box_w) // 2
        y = height - box_h - int(34 * scale)
        if y < 0:
            y = 0

        overlay = frame.copy()
        cv2.rectangle(overlay, (x, y), (x + box_w, y + box_h), DARK, -1)
        cv2.rectangle(overlay, (x, y), (x + box_w, y + box_h),
                      _action_color(state.action), 2)
        cv2.addWeighted(overlay, 0.70 * alpha, frame, 1.0 - 0.70 * alpha, 0, frame)

        color = _action_color(state.action)
        # Fade text by blending a coloured version towards white.
        faded = tuple(int(c * alpha + 245 * (1.0 - alpha)) for c in color)
        _text(
            frame,
            label,
            (x + int(23 * scale), y + box_h - int(14 * scale)),
            font_scale,
            faded,
            thickness,
        )

    def _draw_help(self, frame, height: int, scale: float) -> None:
        lines = [
            ("Q / ESC", "Quit"),
            ("D", "Debug details"),
            ("H", "Toggle help"),
            ("R", "Reset state"),
            ("S", "Save snapshot"),
        ]
        x = 12 + int(14 * scale)
        y = height - int(148 * scale) + int(24 * scale)
        _text(frame, "KEYS", (x, y), 0.42 * scale, GRAY, 1)
        for key, meaning in lines:
            y += int(22 * scale)
            _text(frame, key, (x, y), 0.40 * scale, YELLOW, 1)
            _text(frame, meaning, (x + int(78 * scale), y), 0.40 * scale, WHITE, 1)
