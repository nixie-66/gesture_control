# -*- coding: utf-8 -*-
"""
controllers.py
==============
Media-player back ends.

The gesture engine is platform agnostic; this module is the thin layer that
actually performs actions:

* :class:`WindowsSystemController` - real Windows media keys via ``ctypes``.
* :class:`LinuxSystemController`  - ``playerctl`` / ``pactl`` / ``xdotool``.
* :class:`MacSystemController`    - AppleScript (Music / Spotify / volume).
* :class:`InternalPlayer`         - self-contained OpenCV video player / demo.
* :class:`DryRunController`       - records actions without touching the OS.

Every controller implements the same small interface, so the main loop can
simply call ``getattr(controller, action)()``.
"""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)


# --------------------------------------------------------------------------- #
#  Base interface
# --------------------------------------------------------------------------- #
class MediaController:
    """Common interface and state shared by every back end."""

    name = "base"

    def __init__(self) -> None:
        self.playing: Optional[bool] = None
        self.muted = False
        self.volume = 50

    # Transport --------------------------------------------------------- #
    def play(self) -> None:
        self.playing = True

    def pause(self) -> None:
        self.playing = False

    def play_pause(self) -> None:
        self.playing = not bool(self.playing)

    def next_track(self) -> None:
        pass

    def previous_track(self) -> None:
        pass

    def seek_forward(self) -> None:
        pass

    def seek_backward(self) -> None:
        pass

    # Audio ------------------------------------------------------------- #
    def volume_up(self) -> None:
        self.volume = min(100, self.volume + 5)
        self.muted = False

    def volume_down(self) -> None:
        self.volume = max(0, self.volume - 5)
        self.muted = False

    def mute(self) -> None:
        self.muted = not self.muted

    # Presentation ------------------------------------------------------ #
    def status_line(self) -> str:
        if self.playing is None:
            return "UNKNOWN"
        if self.muted:
            return "MUTED"
        return "PLAYING" if self.playing else "PAUSED"

    def close(self) -> None:
        pass


class DryRunController(MediaController):
    """Simulates state only.  Used by ``--dry-run`` and in tests."""

    name = "dry-run"

    def __init__(self) -> None:
        super().__init__()
        self.playing = True
        self.history: list[tuple[float, str]] = []

    def _record(self, action: str) -> None:
        self.history.append((time.monotonic(), action))

    def play(self) -> None:
        super().play()
        self._record("play")

    def pause(self) -> None:
        super().pause()
        self._record("pause")

    def play_pause(self) -> None:
        super().play_pause()
        self._record("play_pause")

    def volume_up(self) -> None:
        super().volume_up()
        self._record("volume_up")

    def volume_down(self) -> None:
        super().volume_down()
        self._record("volume_down")

    def mute(self) -> None:
        super().mute()
        self._record("mute")

    def next_track(self) -> None:
        self._record("next_track")

    def previous_track(self) -> None:
        self._record("previous_track")

    def seek_forward(self) -> None:
        self._record("seek_forward")

    def seek_backward(self) -> None:
        self._record("seek_backward")

    def status_line(self) -> str:
        return "DRY RUN"


# --------------------------------------------------------------------------- #
#  Windows
# --------------------------------------------------------------------------- #
class WindowsSystemController(MediaController):
    """Send genuine media keys so any foreground player responds."""

    name = "windows"

    VK_PLAY_PAUSE = 0xB3
    VK_NEXT_TRACK = 0xB0
    VK_PREV_TRACK = 0xB1
    VK_VOLUME_UP = 0xAF
    VK_VOLUME_DOWN = 0xAE
    VK_VOLUME_MUTE = 0xAD
    VK_LEFT = 0x25
    VK_RIGHT = 0x27
    KEYEVENTF_KEYUP = 0x0002

    def __init__(self) -> None:
        if not sys.platform.startswith("win"):
            raise RuntimeError("Windows controller requires Windows")
        import ctypes  # local import keeps the module importable elsewhere

        self.user32 = ctypes.windll.user32
        super().__init__()
        self.playing = True

    def _press(self, virtual_key: int, times: int = 1) -> None:
        for _ in range(times):
            self.user32.keybd_event(virtual_key, 0, 0, 0)
            self.user32.keybd_event(virtual_key, 0, self.KEYEVENTF_KEYUP, 0)

    def play(self) -> None:
        if not self.playing:
            self._press(self.VK_PLAY_PAUSE)
            self.playing = True

    def pause(self) -> None:
        if self.playing:
            self._press(self.VK_PLAY_PAUSE)
            self.playing = False

    def play_pause(self) -> None:
        self._press(self.VK_PLAY_PAUSE)
        self.playing = not bool(self.playing)

    def volume_up(self) -> None:
        self._press(self.VK_VOLUME_UP, times=2)
        self.volume = min(100, self.volume + 4)
        self.muted = False

    def volume_down(self) -> None:
        self._press(self.VK_VOLUME_DOWN, times=2)
        self.volume = max(0, self.volume - 4)
        self.muted = False

    def mute(self) -> None:
        self._press(self.VK_VOLUME_MUTE)
        self.muted = not self.muted

    def next_track(self) -> None:
        self._press(self.VK_NEXT_TRACK)

    def previous_track(self) -> None:
        self._press(self.VK_PREV_TRACK)

    def seek_forward(self) -> None:
        self._press(self.VK_RIGHT, times=3)

    def seek_backward(self) -> None:
        self._press(self.VK_LEFT, times=3)


# --------------------------------------------------------------------------- #
#  Linux
# --------------------------------------------------------------------------- #
class LinuxSystemController(MediaController):
    """
    Control the active MPRIS player and the default PulseAudio/PipeWire sink.

    Install at least one transport back end::

        sudo apt install playerctl        # preferred
        sudo apt install xdotool          # fallback media keys

    Volume is handled with ``pactl`` (PulseAudio/PipeWire) or ``amixer``.
    Missing tools are detected at start-up; if no transport tool exists the
    caller falls back to the internal player.
    """

    name = "linux"

    def __init__(self) -> None:
        super().__init__()
        self.playerctl = shutil.which("playerctl")
        self.xdotool = shutil.which("xdotool")
        self.pactl = shutil.which("pactl")
        self.amixer = shutil.which("amixer")
        if not (self.playerctl or self.xdotool):
            raise RuntimeError(
                "No media control back end found. Install 'playerctl' or 'xdotool'."
            )
        self.playing = True
        self._status_cache: Optional[str] = None
        self._status_at = -1e9
        log.info(
            "Linux back ends: playerctl=%s xdotool=%s pactl=%s amixer=%s",
            bool(self.playerctl),
            bool(self.xdotool),
            bool(self.pactl),
            bool(self.amixer),
        )

    # ------------------------------------------------------------------ #
    def _run(self, command: list[str]) -> tuple[int, str]:
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.5,
                check=False,
            )
            return completed.returncode, (completed.stdout or "").strip()
        except (OSError, subprocess.SubprocessError) as exc:
            log.debug("Command %s failed: %s", command, exc)
            return 127, ""

    def _first(self, commands: list[list[str]]) -> bool:
        for command in commands:
            code, _ = self._run(command)
            if code == 0:
                return True
        return False

    def _set_status(self, value: Optional[str]) -> None:
        self._status_cache = value
        self._status_at = time.monotonic()

    # Transport -------------------------------------------------------- #
    def play(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "play"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "XF86AudioPlay"])
        self._first(commands)
        self.playing = True
        self._set_status("PLAYING")

    def pause(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "pause"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "XF86AudioPlay"])
        self._first(commands)
        self.playing = False
        self._set_status("PAUSED")

    def play_pause(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "play-pause"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "XF86AudioPlay"])
        self._first(commands)
        self.playing = not bool(self.playing)
        self._set_status("PLAYING" if self.playing else "PAUSED")

    def next_track(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "next"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "XF86AudioNext"])
        self._first(commands)

    def previous_track(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "previous"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "XF86AudioPrev"])
        self._first(commands)

    def seek_forward(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "position", "5+"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "Right"])
        self._first(commands)

    def seek_backward(self) -> None:
        commands = []
        if self.playerctl:
            commands.append([self.playerctl, "position", "5-"])
        if self.xdotool:
            commands.append([self.xdotool, "key", "Left"])
        self._first(commands)

    # Audio ------------------------------------------------------------ #
    def volume_up(self) -> None:
        commands = []
        if self.pactl:
            commands.append(
                [self.pactl, "set-sink-volume", "@DEFAULT_SINK@", "+5%"]
            )
        if self.amixer:
            commands.append([self.amixer, "-q", "sset", "Master", "5%+"])
        if self.playerctl:
            commands.append([self.playerctl, "volume", "0.05+"])
        self._first(commands)
        self.volume = min(100, self.volume + 5)
        self.muted = False

    def volume_down(self) -> None:
        commands = []
        if self.pactl:
            commands.append(
                [self.pactl, "set-sink-volume", "@DEFAULT_SINK@", "-5%"]
            )
        if self.amixer:
            commands.append([self.amixer, "-q", "sset", "Master", "5%-"])
        if self.playerctl:
            commands.append([self.playerctl, "volume", "0.05-"])
        self._first(commands)
        self.volume = max(0, self.volume - 5)
        self.muted = False

    def mute(self) -> None:
        commands = []
        if self.pactl:
            commands.append(
                [self.pactl, "set-sink-mute", "@DEFAULT_SINK@", "toggle"]
            )
        if self.amixer:
            commands.append([self.amixer, "-q", "sset", "Master", "toggle"])
        self._first(commands)
        self.muted = not self.muted

    # Presentation ----------------------------------------------------- #
    def status_line(self) -> str:
        now = time.monotonic()
        if self.playerctl and now - self._status_at >= 0.75:
            code, output = self._run([self.playerctl, "status"])
            self._status_at = now
            if code == 0 and output:
                first_line = output.splitlines()[0].strip().lower()
                mapping = {
                    "playing": "PLAYING",
                    "paused": "PAUSED",
                    "stopped": "STOPPED",
                }
                self._status_cache = mapping.get(first_line)
        if self.muted:
            return "MUTED"
        if self._status_cache:
            return self._status_cache
        return super().status_line()


# --------------------------------------------------------------------------- #
#  macOS
# --------------------------------------------------------------------------- #
class MacSystemController(MediaController):
    """Best-effort control of Music/Spotify and system output volume."""

    name = "macos"

    _PLAYER_SCRIPT = (
        'if application "Music" is running then\n'
        'tell application "Music" to playpause\n'
        'else if application "Spotify" is running then\n'
        'tell application "Spotify" to playpause\n'
        "end if"
    )

    def __init__(self) -> None:
        if sys.platform != "darwin":
            raise RuntimeError("macOS controller requires macOS")
        self.osascript = shutil.which("osascript")
        if not self.osascript:
            raise RuntimeError("osascript not found")
        super().__init__()
        self.playing = True
        self._status_cache: Optional[str] = None
        self._status_at = -1e9

    def _script(self, script: str) -> tuple[int, str]:
        try:
            result = subprocess.run(
                [self.osascript, "-e", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1.5,
                check=False,
            )
            return result.returncode, (result.stdout or "").strip()
        except (OSError, subprocess.SubprocessError) as exc:
            log.debug("AppleScript failed: %s", exc)
            return 127, ""

    def _player_command(self, command: str) -> None:
        script = (
            'if application "Music" is running then\n'
            f'tell application "Music" to {command}\n'
            'else if application "Spotify" is running then\n'
            f'tell application "Spotify" to {command}\n'
            "end if"
        )
        self._script(script)

    def play(self) -> None:
        self._player_command("play")
        self.playing = True

    def pause(self) -> None:
        self._player_command("pause")
        self.playing = False

    def play_pause(self) -> None:
        self._script(self._PLAYER_SCRIPT)
        self.playing = not bool(self.playing)

    def next_track(self) -> None:
        self._player_command("next track")

    def previous_track(self) -> None:
        self._player_command("previous track")

    def seek_forward(self) -> None:
        self._player_command("set player position to (player position + 5)")

    def seek_backward(self) -> None:
        self._player_command("set player position to (player position - 5)")

    def volume_up(self) -> None:
        self._script(
            "set volume output volume "
            "((output volume of (get volume settings)) + 6)"
        )
        self.volume = min(100, self.volume + 6)
        self.muted = False

    def volume_down(self) -> None:
        self._script(
            "set volume output volume "
            "((output volume of (get volume settings)) - 6)"
        )
        self.volume = max(0, self.volume - 6)
        self.muted = False

    def mute(self) -> None:
        self._script(
            "set volume output muted "
            "not (output muted of (get volume settings))"
        )
        self.muted = not self.muted

    def status_line(self) -> str:
        now = time.monotonic()
        if now - self._status_at >= 1.0:
            self._status_at = now
            script = (
                'if application "Music" is running then\n'
                'tell application "Music" to get player state as string\n'
                'else if application "Spotify" is running then\n'
                'tell application "Spotify" to get player state as string\n'
                "end if"
            )
            code, output = self._script(script)
            if code == 0 and output:
                lowered = output.lower()
                if "playing" in lowered:
                    self._status_cache = "PLAYING"
                elif "paused" in lowered:
                    self._status_cache = "PAUSED"
                elif "stopped" in lowered:
                    self._status_cache = "STOPPED"
        if self.muted:
            return "MUTED"
        if self._status_cache:
            return self._status_cache
        return super().status_line()


# --------------------------------------------------------------------------- #
#  Internal player
# --------------------------------------------------------------------------- #
class InternalPlayer(MediaController):
    """
    A self-contained player used for demos and as a fallback.

    * Video playback is **time based** (not "one frame per camera frame"), so
      the movie runs at its real speed regardless of gesture-processing FPS.
    * Seeking, pausing, resuming and looping work.
    * Without a video file an animated scene demonstrates the controls.
    * Audio is intentionally not handled: OpenCV cannot decode audio.  The
      volume bar is a visual simulation; use system mode for real audio.
    """

    name = "internal"

    def __init__(self, video_path: str | Path | None = None) -> None:
        super().__init__()
        self.playing = True
        self.video_path = str(video_path) if video_path else None
        self.cap = None
        self.fps = 25.0
        self.duration_ms = 0.0
        self.playhead_ms = 0.0
        self._last_read = time.monotonic()
        self._scene_time = 0.0
        self._last_frame = None
        self._last_size: tuple[int, int] | None = None

        if self.video_path and Path(self.video_path).exists():
            import cv2

            self.cap = cv2.VideoCapture(self.video_path)
            if not self.cap.isOpened():
                log.warning("Could not open video %s; using demo scene", self.video_path)
                self.cap = None
            else:
                self.fps = float(self.cap.get(cv2.CAP_PROP_FPS) or 25.0)
                frame_count = float(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                if frame_count > 0 and self.fps > 0:
                    self.duration_ms = frame_count / self.fps * 1000.0
                log.info(
                    "Internal player: %s (%.1f FPS, %.1fs)",
                    self.video_path,
                    self.fps,
                    self.duration_ms / 1000.0,
                )
        else:
            self.video_path = None

    # ------------------------------------------------------------------ #
    def read(self, size: tuple[int, int]):
        """Return the next BGR frame, resized to ``size`` = ``(width, height)``."""
        import cv2

        now = time.monotonic()
        dt = min(0.25, max(0.0, now - self._last_read))
        self._last_read = now

        if self.playing:
            self._scene_time += dt
            if self.cap is not None:
                self.playhead_ms += dt * 1000.0
                if self.duration_ms > 0 and self.playhead_ms >= self.duration_ms:
                    self.playhead_ms = self.playhead_ms % self.duration_ms

        if self.cap is not None:
            self.cap.set(cv2.CAP_PROP_POS_MSEC, self.playhead_ms)
            ok, frame = self.cap.read()
            if not ok:
                self.cap.set(cv2.CAP_PROP_POS_MSEC, 0.0)
                ok, frame = self.cap.read()
                self.playhead_ms = 0.0
            if ok:
                frame = cv2.resize(frame, size)
                self._last_frame = frame
                self._last_size = size
                return frame

        return self._animated_scene(size)

    def _animated_scene(self, size: tuple[int, int]):
        import cv2
        import numpy as np

        width, height = size
        # Vertical gradient background.
        top = np.array([40, 24, 18], dtype=np.float32)
        bottom = np.array([12, 10, 8], dtype=np.float32)
        ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        gradient = top[None, :] * (1.0 - ramp) + bottom[None, :] * ramp
        frame = np.repeat(gradient[:, None, :], width, axis=1).astype(np.uint8)

        cx, cy = width // 2, height // 2
        phase = self._scene_time
        palette = [(80, 200, 255), (255, 140, 80), (140, 255, 140), (255, 90, 180)]
        for i, color in enumerate(palette):
            angle = phase * (0.8 + 0.15 * i) + i * math.pi / 2
            radius = min(width, height) * (0.16 + 0.05 * i)
            x = int(cx + radius * math.cos(angle))
            y = int(cy + radius * math.sin(angle) * 0.65)
            cv2.circle(frame, (x, y), max(10, int(min(width, height) * 0.035)),
                       color, -1, cv2.LINE_AA)
            cv2.circle(frame, (x, y), max(10, int(min(width, height) * 0.035)),
                       (255, 255, 255), 1, cv2.LINE_AA)

        # Play / pause icon.
        icon = max(18, min(width, height) // 9)
        if self.playing:
            cv2.rectangle(frame, (cx - icon // 2 - 4, cy - icon),
                          (cx - 2, cy + icon), (255, 255, 255), -1, cv2.LINE_AA)
            cv2.rectangle(frame, (cx + 2, cy - icon),
                          (cx + icon // 2 + 4, cy + icon), (255, 255, 255), -1,
                          cv2.LINE_AA)
        else:
            pts = np.array([
                [cx - icon // 2, cy - icon],
                [cx - icon // 2, cy + icon],
                [cx + icon, cy],
            ], dtype=np.int32)
            cv2.fillPoly(frame, [pts], (255, 255, 255), cv2.LINE_AA)

        label = "INTERNAL PLAYER  -  GESTURE DEMO"
        cv2.putText(frame, label, (16, 30), cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.45, width / 900.0), (230, 230, 230), 1, cv2.LINE_AA)
        sub = "PAUSED" if not self.playing else "PLAYING"
        cv2.putText(frame, sub, (16, height - 20), cv2.FONT_HERSHEY_SIMPLEX,
                    max(0.5, width / 700.0), (0, 220, 255), 2, cv2.LINE_AA)

        # Looping progress bar.
        margin = 16
        bar_y = height - 12
        span = max(1, width - 2 * margin)
        cycle = (self._scene_time * 0.15) % 1.0
        cv2.rectangle(frame, (margin, bar_y - 3), (margin + span, bar_y),
                      (90, 90, 90), -1)
        cv2.rectangle(frame, (margin, bar_y - 3),
                      (margin + int(span * cycle), bar_y), (0, 220, 255), -1)

        self._last_frame = frame
        self._last_size = size
        return frame

    # ------------------------------------------------------------------ #
    def play(self) -> None:
        self.playing = True

    def pause(self) -> None:
        self.playing = False

    def play_pause(self) -> None:
        self.playing = not self.playing

    def seek(self, seconds: float) -> None:
        if self.cap is None:
            return
        target = self.playhead_ms + seconds * 1000.0
        if self.duration_ms > 0:
            target = target % self.duration_ms
        self.playhead_ms = max(0.0, target)

    def seek_forward(self) -> None:
        self.seek(5.0)

    def seek_backward(self) -> None:
        self.seek(-5.0)

    def next_track(self) -> None:
        self.playhead_ms = 0.0

    def previous_track(self) -> None:
        self.playhead_ms = 0.0

    def volume_up(self) -> None:
        self.volume = min(100, self.volume + 5)
        self.muted = False

    def volume_down(self) -> None:
        self.volume = max(0, self.volume - 5)
        self.muted = False

    def mute(self) -> None:
        self.muted = not self.muted

    def status_line(self) -> str:
        if self.muted:
            return "MUTED"
        return "PLAYING" if self.playing else "PAUSED"

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


# --------------------------------------------------------------------------- #
#  Factory
# --------------------------------------------------------------------------- #
def _build_system_controller() -> MediaController:
    if sys.platform.startswith("win"):
        return WindowsSystemController()
    if sys.platform.startswith("linux"):
        return LinuxSystemController()
    if sys.platform == "darwin":
        return MacSystemController()
    raise RuntimeError(f"System control is not supported on {sys.platform}")


def create_controller(
    mode: str = "auto",
    video_path: str | Path | None = None,
    dry_run: bool = False,
) -> tuple[MediaController, str]:
    """
    Build a controller.

    ``mode`` is ``auto``, ``system`` or ``internal``.  In ``auto`` mode the
    program tries the platform back end first and silently falls back to the
    internal player.  ``dry_run`` never touches the operating system.
    """
    if dry_run:
        return DryRunController(), "dry-run"

    if mode in ("auto", "system"):
        try:
            controller = _build_system_controller()
            return controller, "system"
        except Exception as exc:  # noqa: BLE001 - deliberate fallback
            if mode == "system":
                log.warning("System control unavailable (%s); using internal player", exc)
            else:
                log.info("System control unavailable (%s); using internal player", exc)

    return InternalPlayer(video_path), "internal"
