# -*- coding: utf-8 -*-
"""
gesture_control.py
==================
Real-time hand-gesture media controller.

Default gesture map
-------------------
    open palm    -> pause                    thumbs up    -> volume up
    peace sign   -> play                     thumbs down  -> volume down
    fist         -> mute                     pointing     -> next track
    three        -> previous track           OK sign      -> play / pause
    L shape      -> swipe left/right to seek

Quick start
-----------
    python gesture_control.py                  # control the real media player (default)
    python gesture_control.py --mode internal  # built-in player + demo scene
    python gesture_control.py --fast           # low-latency preset
    python gesture_control.py --source video.mp4
    python gesture_control.py --list-gestures
    python gesture_control.py --print-config

Press ``q`` or ``Esc`` to quit.  Press ``h`` for the on-screen key help.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

from config import (
    AppConfig,
    KNOWN_ACTIONS,
    default_config_path,
    load_config,
)
from gesture_logic import GESTURES, GESTURE_DESCRIPTIONS, select_primary_hand

__version__ = "2.0.0"

log = logging.getLogger("gesture_control")


# --------------------------------------------------------------------------- #
#  CLI
# --------------------------------------------------------------------------- #
def _parse_window_size(value: str) -> tuple[int, int]:
    """Parse ``WxH``, ``W``, ``Wx`` or ``native`` into ``(width, height)``."""
    text = value.strip().lower().replace(" ", "")
    if text in ("", "native", "auto", "0"):
        return 0, 0
    parts = text.split("x")
    if len(parts) > 2 or not parts[0]:
        raise argparse.ArgumentTypeError(
            "expected WxH (e.g. 800x450), W (auto height) or 'native'"
        )
    try:
        width = int(parts[0])
        height = int(parts[1]) if len(parts) == 2 and parts[1] else 0
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc
    if width < 0 or height < 0:
        raise argparse.ArgumentTypeError("window size cannot be negative")
    return width, height


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gesture-control",
        description=(
            "Control a media player with hand gestures using MediaPipe Hands. "
            "The pipeline is smoothed, debounced and cross-platform."
        ),
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--version", action="store_true", help="Print version and exit")
    parser.add_argument(
        "--list-gestures",
        action="store_true",
        help="Print supported gestures and their default actions, then exit",
    )
    parser.add_argument(
        "--list-actions",
        action="store_true",
        help="Print supported controller actions, then exit",
    )
    parser.add_argument(
        "--print-config",
        action="store_true",
        help="Print the effective configuration as JSON, then exit",
    )
    parser.add_argument("--config", help="Path to a JSON configuration file")
    parser.add_argument(
        "--source",
        help="Camera index (e.g. 0) or path to a video file. Default: config camera.index",
    )
    parser.add_argument(
        "--mode",
        choices=["auto", "system", "internal"],
        default="system",
        help=(
            "system = control real media players (default); "
            "auto = system with internal fallback; "
            "internal = built-in player only"
        ),
    )
    parser.add_argument("--video", help="Video file for the internal player")
    parser.add_argument("--save", help="Write the annotated frames to this MP4 file")
    parser.add_argument("--no-show", action="store_true", help="Do not open a window")
    parser.add_argument("--max-frames", type=int, default=0,
                        help="Stop after N frames (0 = unlimited)")
    parser.add_argument("--loop", action="store_true",
                        help="Restart video sources when they reach the end")
    parser.add_argument("--width", type=int, help="Override camera capture width")
    parser.add_argument("--height", type=int, help="Override camera capture height")
    parser.add_argument("--process-width", type=int,
                        help="Resize frames to this width before MediaPipe (0 = off)")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Low-latency preset: 480 px MediaPipe input, 3-frame confirmation, 50 ms hold",
    )
    parser.add_argument("--two-hands", action="store_true",
                        help="Track up to two hands (the largest is used for gestures)")
    parser.add_argument("--no-mirror", action="store_true",
                        help="Do not mirror the camera image")
    parser.add_argument("--no-smoothing", action="store_true",
                        help="Disable One Euro landmark smoothing")
    parser.add_argument("--no-landmarks", action="store_true",
                        help="Do not draw the hand skeleton")
    parser.add_argument("--no-hud", action="store_true", help="Disable the HUD")
    parser.add_argument("--fullscreen", action="store_true", help="Start full-screen")
    parser.add_argument(
        "--window-size",
        type=_parse_window_size,
        metavar="WxH",
        help="Window size, e.g. 800x450 or 800 (auto height); 'native' = frame size",
    )
    parser.add_argument(
        "--resizable",
        action="store_true",
        help="Allow resizing the window (disables the auto-fit fixed-size mode)",
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Simulate actions without touching the operating system")
    parser.add_argument("--log-level", default="INFO",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    parser.add_argument("--log-file", help="Also write logs to this file")
    return parser


def _configure_logging(level: str, log_file: str | None) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_file:
        path = Path(log_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(path, encoding="utf-8"))
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format="%(asctime)s [%(levelname)s] %(message)s",
        datefmt="%H:%M:%S",
        handlers=handlers,
        force=True,
    )


def _apply_fast_preset(config: AppConfig) -> None:
    """Trade a little accuracy for noticeably lower latency."""
    config.tracking.process_width = 480
    config.gestures.stable_frames = 3
    config.gestures.min_hold_s = 0.05
    config.gestures.release_hold_s = 0.35
    config.gestures.warmup_s = 0.15
    config.gestures.repeat_interval_s = 0.20
    config.tracking.smoothing_min_cutoff = 1.5


def _apply_overrides(config: AppConfig, args: argparse.Namespace) -> None:
    if getattr(args, "fast", False):
        _apply_fast_preset(config)
    if args.width is not None:
        config.camera.width = args.width
    if args.height is not None:
        config.camera.height = args.height
    if args.process_width is not None:
        config.tracking.process_width = args.process_width
    if args.two_hands:
        config.tracking.max_hands = 2
    if args.no_mirror:
        config.tracking.mirror = False
    if args.no_smoothing:
        config.tracking.smoothing = False
    if args.no_landmarks:
        config.display.show_landmarks = False
    if args.no_hud:
        config.display.hud = False
    if args.window_size is not None:
        config.display.window_width, config.display.window_height = args.window_size


def _print_gestures() -> None:
    from config import DEFAULT_ACTIONS

    print(f"{'Gesture':<14} {'Default action':<16} Description")
    print("-" * 72)
    for gesture in GESTURES:
        action = DEFAULT_ACTIONS.get(gesture) or "-"
        print(f"{gesture:<14} {action:<16} {GESTURE_DESCRIPTIONS.get(gesture, '')}")


def _fit_to_box(cv2, frame, box_w: int, box_h: int):
    """Scale ``frame`` into ``box_w`` x ``box_h`` and pad with black.

    This keeps the OpenCV window free of white letterboxing: the displayed
    image always has exactly the requested size, so the window client area is
    filled edge to edge.
    """
    if box_w <= 0 and box_h <= 0:
        return frame
    height, width = frame.shape[:2]
    if box_w <= 0:
        box_w = int(round(box_h * width / height))
    if box_h <= 0:
        box_h = int(round(box_w * height / width))
    scale = min(box_w / width, box_h / height)
    new_w = max(1, int(round(width * scale)))
    new_h = max(1, int(round(height * scale)))
    resized = cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)
    if new_w == box_w and new_h == box_h:
        return resized
    top = (box_h - new_h) // 2
    bottom = box_h - new_h - top
    left = (box_w - new_w) // 2
    right = box_w - new_w - left
    return cv2.copyMakeBorder(
        resized, top, bottom, left, right, cv2.BORDER_CONSTANT, value=(0, 0, 0)
    )


# --------------------------------------------------------------------------- #
#  Main loop
# --------------------------------------------------------------------------- #
def run(args: argparse.Namespace, config: AppConfig) -> int:
    try:
        import cv2
    except ImportError:
        log.error("OpenCV is not installed. Run: pip install -r requirements.txt")
        return 2

    try:
        from gestures import HandTracker, draw_hand
    except ImportError as exc:
        log.error("Could not import MediaPipe/OpenCV: %s", exc)
        log.error("Use Python 3.10-3.12 and run: pip install -r requirements.txt")
        return 2

    from controllers import create_controller
    from gesture_engine import ActionDispatcher, GestureStabilizer
    from gesture_logic import SwipeDetector, classify_gesture, palm_center
    from hud import HUD, HUDState

    # ------------------------------------------------------------------ #
    #  Source + controller
    # ------------------------------------------------------------------ #
    source: str | int = args.source if args.source is not None else config.camera.index
    if isinstance(source, str) and source.isdigit():
        source = int(source)

    internal_video = args.video
    if internal_video is None and isinstance(source, str):
        internal_video = source  # a file used as camera input doubles as demo video

    controller, mode = create_controller(args.mode, internal_video, args.dry_run)
    log.info(
        "Controller: %s (%s) | source: %s | mode: %s",
        controller.__class__.__name__,
        mode,
        source,
        args.mode,
    )

    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        log.error("Could not open source %r", source)
        log.error(
            "Check that the camera is not in use, try --source 1, "
            "or pass a video file."
        )
        return 1

    if isinstance(source, int):
        if config.camera.width > 0:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, config.camera.width)
        if config.camera.height > 0:
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, config.camera.height)

    source_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    writer_fps = source_fps if 1.0 <= source_fps <= 120.0 else 25.0

    tracker = HandTracker(
        max_hands=config.tracking.max_hands,
        model_complexity=config.tracking.model_complexity,
        min_detection_confidence=config.tracking.min_detection_confidence,
        min_tracking_confidence=config.tracking.min_tracking_confidence,
        smoothing=config.tracking.smoothing,
        smoothing_min_cutoff=config.tracking.smoothing_min_cutoff,
        smoothing_beta=config.tracking.smoothing_beta,
    )

    stabilizer = GestureStabilizer(
        stable_frames=config.gestures.stable_frames,
        min_hold_s=config.gestures.min_hold_s,
        release_hold_s=config.gestures.release_hold_s,
    )
    dispatcher = ActionDispatcher(
        mapping=config.actions,
        repeatable=config.repeatable_actions,
        repeat_interval_s=config.gestures.repeat_interval_s,
    )
    swipe_detector = None
    if config.swipe.enabled:
        swipe_detector = SwipeDetector(
            min_distance=config.swipe.min_distance,
            max_duration_s=config.swipe.max_duration_s,
            cooldown_s=config.swipe.cooldown_s,
            axis_ratio=config.swipe.axis_ratio,
        )

    hud = HUD() if config.display.hud else None
    help_visible = config.display.show_help
    debug = False

    # ------------------------------------------------------------------ #
    #  State
    # ------------------------------------------------------------------ #
    writer = None
    window_created = False
    frame_index = 0
    action_count = 0
    fps = 0.0
    previous_time = time.monotonic()
    started_at = previous_time
    action_text: str | None = None
    action_time = -1e9
    swipe_text: str | None = None
    swipe_time = -1e9

    if args.save:
        save_path = Path(args.save)
        save_path.parent.mkdir(parents=True, exist_ok=True)
        log.info("Saving annotated output to %s", save_path)

    log.info("Started. Press q or Esc to quit.")
    exit_reason = "source ended"
    try:
        while True:
            ok, frame = cap.read()
            if not ok and args.loop and isinstance(source, str) and frame_index > 0:
                # Some backends refuse to seek back to frame 0; reopening the
                # capture is the most reliable way to restart a video file.
                cap.release()
                cap = cv2.VideoCapture(source)
                ok, frame = cap.read()
                if ok:
                    log.info("Looped back to the start of %s", source)
            if not ok:
                if frame_index == 0:
                    log.error("The source opened but returned no frames.")
                    exit_reason = "no frames"
                break

            if config.tracking.mirror:
                frame = cv2.flip(frame, 1)

            display = frame
            processed = frame
            process_width = config.tracking.process_width
            if process_width and frame.shape[1] > process_width:
                scale = process_width / float(frame.shape[1])
                processed = cv2.resize(
                    frame,
                    (process_width, max(1, int(round(frame.shape[0] * scale)))),
                    interpolation=cv2.INTER_AREA,
                )

            hands = tracker.process(processed)
            primary = select_primary_hand(hands)
            gesture = (
                classify_gesture(
                    primary,
                    pinch_threshold=config.gestures.pinch_threshold,
                )
                if primary is not None
                else None
            )

            now = time.monotonic()
            if config.gestures.warmup_s > 0 and now - started_at < config.gestures.warmup_s:
                # Ignore the first fraction of a second: MediaPipe often needs a
                # few frames to lock onto a hand, and transient poses should not
                # trigger actions.
                stabilizer.reset()
                dispatcher.reset()
                stabilized = stabilizer.update(None, now)
            else:
                stabilized = stabilizer.update(gesture, now)
            action = dispatcher.update(stabilized.stable, now)

            # Dynamic swipe gesture (L shape by default).
            if (
                swipe_detector is not None
                and primary is not None
                and stabilized.stable in config.swipe.gestures
            ):
                proc_height, proc_width = processed.shape[:2]
                palm_x, palm_y = palm_center(primary["points_px"])
                event = swipe_detector.update(
                    palm_x / max(proc_width, 1),
                    palm_y / max(proc_height, 1),
                    now,
                )
                if event is not None:
                    swipe_action = config.swipe.actions.get(event.direction)
                    if swipe_action:
                        action = swipe_action
                        swipe_text = event.direction
                        swipe_time = now
                        log.debug(
                            "Swipe %s (%.2f in %.2fs) -> %s",
                            event.direction,
                            event.distance,
                            event.duration,
                            swipe_action,
                        )
            elif swipe_detector is not None:
                # Keep samples only while the swipe gesture is held.
                swipe_detector.reset()

            if action:
                action_text = action
                action_time = now
                action_count += 1
                method = getattr(controller, action, None)
                if method is None:
                    log.warning("Action %r is not implemented by %s", action, mode)
                else:
                    try:
                        method()
                    except Exception:  # noqa: BLE001 - never crash the loop
                        log.exception("Action %r failed", action)
                log.info(
                    "[%6.1fs] %-14s -> %s",
                    now - started_at,
                    stabilized.stable or gesture or "?",
                    action,
                )

            # FPS (exponential moving average).
            dt = max(1e-9, now - previous_time)
            previous_time = now
            instantaneous = 1.0 / dt
            fps = instantaneous if fps == 0.0 else 0.9 * fps + 0.1 * instantaneous

            if config.display.show_landmarks and primary is not None:
                for hand in hands:
                    if hand is primary:
                        draw_hand(display, hand)
                    else:
                        draw_hand(
                            display,
                            hand,
                            color=(120, 120, 120),
                            joint_color=(165, 165, 165),
                            thickness=1,
                            radius=2,
                        )

            if hud is not None:
                state = HUDState(
                    gesture=gesture,
                    stable=stabilized.stable,
                    candidate=stabilized.candidate,
                    progress=stabilized.progress,
                    action=action_text,
                    action_age=now - action_time,
                    swipe=swipe_text,
                    swipe_age=now - swipe_time,
                    fps=fps,
                    mode=mode,
                    hands=len(hands),
                    help_visible=help_visible,
                    debug=debug,
                )
                display = hud.draw(display, state, controller)

            if args.save:
                if writer is None:
                    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                    writer = cv2.VideoWriter(
                        args.save,
                        fourcc,
                        writer_fps,
                        (display.shape[1], display.shape[0]),
                    )
                    if not writer.isOpened():
                        log.error("Could not open video writer for %s", args.save)
                        writer = None
                        args.save = None
                if writer is not None:
                    writer.write(display)

            if not args.no_show:
                if not window_created:
                    # GUI_NORMAL hides OpenCV's Qt toolbar/status bar.  A
                    # fixed-size (autosize) window also makes tiling
                    # compositors float it, and guarantees there is no white
                    # letterbox around the camera image.
                    if args.fullscreen or args.resizable:
                        flags = cv2.WINDOW_NORMAL | cv2.WINDOW_GUI_NORMAL
                    else:
                        flags = cv2.WINDOW_AUTOSIZE | cv2.WINDOW_GUI_NORMAL
                    cv2.namedWindow("Gesture Control", flags)
                    if args.fullscreen:
                        cv2.setWindowProperty(
                            "Gesture Control",
                            cv2.WND_PROP_FULLSCREEN,
                            cv2.WINDOW_FULLSCREEN,
                        )
                    elif args.resizable and config.display.window_width > 0:
                        win_w = config.display.window_width
                        win_h = config.display.window_height
                        if win_h <= 0:
                            frame_h, frame_w = display.shape[:2]
                            win_h = int(round(win_w * frame_h / frame_w))
                        cv2.resizeWindow("Gesture Control", win_w, win_h)
                    window_created = True

                window_frame = display
                if not args.fullscreen:
                    window_frame = _fit_to_box(
                        cv2,
                        display,
                        config.display.window_width,
                        config.display.window_height,
                    )
                cv2.imshow("Gesture Control", window_frame)
                key = cv2.waitKey(1) & 0xFF
                if key in (27, ord("q"), ord("Q")):
                    exit_reason = "quit key"
                    break
                if key in (ord("d"), ord("D")):
                    debug = not debug
                elif key in (ord("h"), ord("H")):
                    help_visible = not help_visible
                elif key in (ord("r"), ord("R")):
                    stabilizer.reset()
                    dispatcher.reset()
                    if swipe_detector is not None:
                        swipe_detector.reset()
                    action_text = None
                    action_time = -1e9
                    log.info("Gesture state reset")
                elif key in (ord("s"), ord("S")):
                    snapshots = Path("snapshots")
                    snapshots.mkdir(exist_ok=True)
                    name = time.strftime("gesture_%Y%m%d_%H%M%S.png")
                    snapshot_path = snapshots / name
                    if cv2.imwrite(str(snapshot_path), display):
                        log.info("Snapshot saved to %s", snapshot_path)
                    else:
                        log.warning("Could not save snapshot to %s", snapshot_path)
                elif key == ord(" "):
                    controller.play_pause()
                    action_text = "play_pause"
                    action_time = time.monotonic()

            frame_index += 1
            if args.max_frames and frame_index >= args.max_frames:
                exit_reason = "max frames"
                break

    except KeyboardInterrupt:
        exit_reason = "interrupted"
        log.info("Interrupted by user")
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        tracker.close()
        controller.close()
        if window_created:
            cv2.destroyAllWindows()

    elapsed = max(1e-9, time.monotonic() - started_at)
    log.info(
        "Done (%s). frames=%d time=%.1fs avg_fps=%.1f actions=%d",
        exit_reason,
        frame_index,
        elapsed,
        frame_index / elapsed,
        action_count,
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.version:
        print(f"gesture-control {__version__}")
        return 0
    if args.list_gestures:
        _print_gestures()
        return 0
    if args.list_actions:
        for action in KNOWN_ACTIONS:
            print(action)
        return 0

    config_path = args.config
    if config_path is None and default_config_path().exists():
        config_path = str(default_config_path())
        log.info("Using configuration from %s", config_path)

    try:
        config = load_config(config_path) if config_path else AppConfig()
    except (OSError, ValueError) as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2

    _apply_overrides(config, args)

    if args.print_config:
        print(json.dumps(config.to_dict(), indent=2))
        return 0

    _configure_logging(args.log_level, args.log_file)
    log.info("gesture-control %s", __version__)
    return run(args, config)


if __name__ == "__main__":
    sys.exit(main())
