# -*- coding: utf-8 -*-
"""
gestures.py
===========
MediaPipe Hands wrapper.

This module contains only the parts that need OpenCV/MediaPipe:

* :class:`HandTracker` runs MediaPipe and returns smoothed landmarks.
* :func:`draw_hand` renders the skeleton from the **smoothed** points, so the
  on-screen hand is as steady as the predicted gesture.
* :func:`classify_gesture` and the other geometry helpers are re-exported from
  :mod:`gesture_logic`, which has no heavy dependencies and is unit-tested.

MediaPipe landmark layout (21 points):

    0      wrist
    1-4    thumb (CMC, MCP, IP, TIP)
    5-8    index / 9-12 middle / 13-16 ring / 17-20 pinky
           (MCP, PIP, DIP, TIP)
"""

from __future__ import annotations

import time

import cv2
import mediapipe as mp

from gesture_logic import (  # re-exported for convenience / backwards compatibility
    FOUR_FINGERS,
    GESTURES,
    HAND_CONNECTIONS,
    MCP_IDS,
    PIP_IDS,
    TIP_IDS,
    classify_gesture,
    finger_states,
    fingers_up,
    palm_center,
    palm_size,
    pinch_ratio,
    thumb_extended,
)
from smoothing import LandmarkSmoother

if not hasattr(mp, "solutions") or not hasattr(mp.solutions, "hands"):
    raise ImportError(
        "This build of MediaPipe does not include the legacy 'solutions' API. "
        "Install the pinned version with: pip install 'mediapipe==0.10.21' "
        "(MediaPipe 0.10.30+ only ships the newer Tasks API)."
    )

mp_hands = mp.solutions.hands


class HandTracker:
    """Thin, smoothing-enabled wrapper around ``mediapipe.solutions.hands``."""

    def __init__(
        self,
        max_hands: int = 1,
        model_complexity: int = 0,
        min_detection_confidence: float = 0.60,
        min_tracking_confidence: float = 0.60,
        smoothing: bool = True,
        smoothing_min_cutoff: float = 1.0,
        smoothing_beta: float = 0.02,
    ) -> None:
        self.max_hands = max_hands
        self.hands = mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=max_hands,
            model_complexity=model_complexity,  # 0 = fastest, CPU friendly
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.smoothing = smoothing
        self._smoothers: dict[int, LandmarkSmoother] = {}
        self._smoothing_min_cutoff = smoothing_min_cutoff
        self._smoothing_beta = smoothing_beta

    def process(self, frame_bgr, timestamp: float | None = None) -> list[dict]:
        """
        Detect hands in a BGR frame.

        Returns a list of dictionaries::

            {
                "points":     [(x, y), ...],   # normalised, smoothed
                "points_px":  [(x, y), ...],   # pixels in ``frame_bgr``
                "handedness": "Left" | "Right",
                "score":      float,           # handedness confidence
                "aspect":     width / height,
                "landmarks":  mediapipe landmarks,
            }
        """
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        result = self.hands.process(rgb)
        hands: list[dict] = []
        if not result.multi_hand_landmarks:
            return hands

        if timestamp is None:
            timestamp = time.monotonic()
        height, width = frame_bgr.shape[:2]

        for index, landmarks in enumerate(result.multi_hand_landmarks):
            handedness = "Right"
            score = 0.0
            if result.multi_handedness and index < len(result.multi_handedness):
                classification = result.multi_handedness[index].classification[0]
                handedness = classification.label
                score = float(classification.score)

            points = [(float(p.x), float(p.y)) for p in landmarks.landmark]
            if self.smoothing:
                smoother = self._smoothers.get(index)
                if smoother is None:
                    smoother = LandmarkSmoother(
                        min_cutoff=self._smoothing_min_cutoff,
                        beta=self._smoothing_beta,
                    )
                    self._smoothers[index] = smoother
                points = smoother.smooth(points, timestamp)

            points_px = [(int(x * width), int(y * height)) for x, y in points]
            hands.append(
                {
                    "points": points,
                    "points_px": points_px,
                    "handedness": handedness,
                    "score": score,
                    "aspect": width / max(height, 1),
                    "landmarks": landmarks,
                }
            )

        return hands

    def close(self) -> None:
        self.hands.close()


# --------------------------------------------------------------------------- #
#  Rendering
# --------------------------------------------------------------------------- #
def draw_hand(
    frame,
    hand: dict,
    color: tuple[int, int, int] = (0, 200, 255),
    joint_color: tuple[int, int, int] = (255, 255, 255),
    thickness: int = 2,
    radius: int = 3,
) -> None:
    """Draw the skeleton from the (possibly smoothed) normalised points."""
    height, width = frame.shape[:2]
    points = [
        (int(x * width), int(y * height)) for x, y in hand["points"]
    ]

    for start, end in HAND_CONNECTIONS:
        cv2.line(frame, points[start], points[end], color, thickness, cv2.LINE_AA)

    for joint in points:
        cv2.circle(frame, joint, radius, joint_color, -1, cv2.LINE_AA)

    for name in ("thumb", "index", "middle", "ring", "pinky"):
        cv2.circle(frame, points[TIP_IDS[name]], radius + 2, (0, 255, 0), -1,
                   cv2.LINE_AA)

    wrist_x, wrist_y = points[0]
    cv2.putText(
        frame,
        f"{hand.get('handedness', 'Hand')} {hand.get('score', 0.0):.2f}",
        (wrist_x + 8, wrist_y + 18),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.45,
        joint_color,
        1,
        cv2.LINE_AA,
    )


def draw_gesture_label(
    frame,
    text: str,
    color: tuple[int, int, int] = (0, 255, 0),
    y: int = 40,
) -> None:
    """Small helper kept for compatibility."""
    cv2.putText(
        frame, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2, cv2.LINE_AA
    )


__all__ = [
    "HandTracker",
    "draw_hand",
    "draw_gesture_label",
    "classify_gesture",
    "finger_states",
    "fingers_up",
    "thumb_extended",
    "palm_center",
    "palm_size",
    "pinch_ratio",
    "GESTURES",
    "TIP_IDS",
    "MCP_IDS",
    "PIP_IDS",
    "FOUR_FINGERS",
]
