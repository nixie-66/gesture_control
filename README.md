<p align="center">
  <img src="images/banner.png" alt="Hand Gesture Media Control — a tracked hand next to a media player interface" width="100%">
</p>

<h1 align="center">Hand Gesture Media Control</h1>

<p align="center">
  Real-time media control through hand gestures, built with
  <strong>MediaPipe Hands</strong> and <strong>OpenCV</strong>.
</p>

<p align="center">
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%E2%80%933.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10 to 3.12"></a>
  <a href="https://developers.google.com/mediapipe"><img src="https://img.shields.io/badge/MediaPipe-0.10.21-00A67E?style=flat-square" alt="MediaPipe 0.10.21"></a>
  <a href="https://opencv.org/"><img src="https://img.shields.io/badge/OpenCV-4.x-5C3EE8?style=flat-square&logo=opencv&logoColor=white" alt="OpenCV 4.x"></a>
  <img src="https://img.shields.io/badge/tests-65%20passing-2EA043?style=flat-square" alt="65 tests passing">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-0B1220?style=flat-square" alt="Windows, Linux and macOS">
</p>

---

## Overview

**Hand Gesture Media Control** turns a webcam into a remote control. Hold a
simple hand pose in front of the camera and the application plays, pauses,
changes the volume, skips tracks, or seeks — no keyboard required.

The project is designed as a complete, inspectable pipeline rather than a demo
script:

- rotation- and scale-invariant gesture geometry,
- One Euro smoothing for steady landmarks,
- frame- and time-based debouncing for reliable triggers,
- a separate action dispatcher for one-shot and repeatable actions,
- cross-platform controllers for real media players,
- a self-contained player for demos without external software,
- a typed JSON configuration and a 65-test suite that runs without a camera.

All processing happens locally. No camera frames leave the machine.

> **Version 2.0** — geometry-based classifier, swipe gestures, cross-platform
> back ends, richer HUD, small auto-fitting preview window, JSON configuration,
> and 65 dependency-free unit tests.

---

## Demo

<p align="center">
  <img src="images/demo.gif" alt="Animated demo: a thumbs-up gesture is recognised and triggers volume up" width="620">
</p>

<p align="center">
  <em>Live preview: the thumbs-up pose is stabilised, mapped to <code>volume_up</code>,
  and shown in the HUD.</em>
</p>

The screenshot below shows the same window at rest, with the skeleton overlay,
gesture progress, player state and action toast:

<p align="center">
  <img src="images/live_preview.png" alt="Application window showing the HUD, hand skeleton and volume-up action" width="640">
</p>

---

## Contents

- [Overview](#overview)
- [Demo](#demo)
- [Features](#features)
- [Gesture guide](#gesture-guide)
- [Getting started](#getting-started)
  - [Requirements](#requirements)
  - [Installation](#installation)
  - [Quick start](#quick-start)
- [Running](#running)
  - [Windows](#windows)
  - [Linux](#linux)
  - [Controller modes](#controller-modes)
  - [Without a camera](#without-a-camera)
- [Platform support](#platform-support)
- [Configuration](#configuration)
- [Command-line reference](#command-line-reference)
- [How it works](#how-it-works)
- [Project structure](#project-structure)
- [Testing](#testing)
- [Performance tips](#performance-tips)
- [Troubleshooting](#troubleshooting)
- [Design decisions and limitations](#design-decisions-and-limitations)
- [Roadmap](#roadmap)
- [References](#references)

---

## Features

### Recognition

- 21-landmark hand tracking with MediaPipe Hands, tuned for CPU
  (`model_complexity=0`).
- Rotation-, translation- and scale-invariant finger detection based on joint
  angles and wrist-distance ratios — not “fingertip above knuckle” heuristics.
- Eleven recognised poses: open palm, fist, peace, three, pointing, rock,
  L-shape, thumbs up/down, OK sign and pinch.
- **One Euro filter** on every landmark: steady when the hand is still,
  responsive when it moves quickly.
- **Temporal stabilisation**: a pose must be held for a number of frames *and*
  a minimum time before it fires.
- **Swipe detection** for fast horizontal palm movement (seek forward/backward).

### Control

- **Windows** — native media keys through `ctypes`, working with any foreground
  player.
- **Linux** — `playerctl` for MPRIS players, `pactl` or `amixer` for volume,
  `xdotool` media-key fallback on X11.
- **macOS** — AppleScript control of Music/Spotify and system volume.
- **Internal player** — a self-contained OpenCV video player with playback,
  seeking and looping, for demos without external software.
- **Dry-run mode** — exercise the full pipeline without touching the OS.

### Ergonomics

- Typed JSON configuration with strict validation and clear error messages.
- HUD with gesture progress, action toast, player state, volume, FPS, mode,
  hand count, swipe indicator and an optional debug line.
- Keyboard shortcuts, snapshot capture and optional MP4 recording.
- A small, auto-fitting preview window that stays out of the way.
- Standard-library-only tests for the geometry and temporal logic.

---

## Gesture guide

Hold the pose steadily for a moment. Actions can be remapped in
`config.json`.

| Gesture | Emoji | Pose | Default action |
|:--|:--:|:--|:--|
| `open_palm` | ✋ | All five fingers spread | ⏸️ Pause |
| `peace` | ✌️ | Index and middle finger up | ▶️ Play |
| `fist` | ✊ | Closed hand | — *(intentionally unmapped)* |
| `thumbs_up` | 👍 | Thumb up, other fingers closed | 🔊 Volume up |
| `thumbs_down` | 👎 | Thumb down, other fingers closed | 🔉 Volume down |
| `pointing` | ☝️ | Index finger only | ⏭️ Next track |
| `three` | 3️⃣ | Index, middle and ring finger up | ⏮️ Previous track |
| `ok_sign` | 👌 | Thumb and index touch, other fingers up | ⏯️ Play / pause |
| `l_shape` | 🅻 | Thumb and index form an L | ↔️ Swipe to seek |
| `rock` | 🤟 | Index and pinky up | — *(free for remapping)* |
| `pinch` | 🤏 | Thumb and index pinch, other fingers closed | — *(free for remapping)* |

The classifier returns `unknown` for poses it does not recognise.

> **Mute is not mapped by default.** A closed fist is easy to make by accident,
> and an unexpected mute is disruptive. Set `"fist": "mute"` in `config.json`
> to enable it, or map `mute` to another gesture.

### Why the geometry rules are more robust

Older implementations compared fingertip `y` coordinates with knuckle `y`
coordinates, which fails as soon as the hand is rotated or the camera is tilted.
This project instead uses:

- **Finger extension** — the PIP joint angle must be close to 180°, and the
  fingertip must be farther from the wrist than the PIP joint. Both checks are
  invariant to rotation, translation and scale.
- **Thumb extension** — the angle at the thumb IP joint plus the ratio between
  the thumb-tip-to-palm-centre distance and the palm size. Measuring from the
  palm centre keeps the test stable when the frame is mirrored and rejects a
  thumb tucked across the fingers.
- **Palm size** — wrist-to-middle-knuckle distance, used to normalise every
  other distance so the camera distance does not matter.
- **Aspect correction** — normalised MediaPipe coordinates are scaled by
  `width / height` before angles are computed, so a wide camera does not distort
  the hand geometry.

---

## Getting started

### Requirements

- A webcam, or a video file for the no-camera demo.
- **Python 3.10, 3.11 or 3.12.** MediaPipe has no wheels for Python 3.13+ yet.
  On rolling distributions (for example Arch Linux) the system `python` is
  newer, so create the virtual environment with 3.12 via `uv`, `pyenv` or
  `python312`.
- **MediaPipe 0.10.21** is pinned: 0.10.30+ removed the legacy
  `mp.solutions` hand API used by this project.
- Windows 10/11, Linux, or macOS.
- Optional Linux tools:
  - `playerctl` — control MPRIS players (Spotify, VLC, MPV, browsers, …).
  - `pactl` (package `libpulse`) or `amixer` — volume and mute.
  - `xdotool` — media-key fallback on X11 (not needed on Wayland).
- `ffmpeg` — only for the no-camera demo and video conversion.

### Installation

The project uses a virtual environment so the system Python is never modified.

#### Windows 10 and 11

1. Install **Python 3.12** from
   <https://www.python.org/downloads/windows/> and tick
   **“Add python.exe to PATH”** during setup.
2. Open **PowerShell** in the project folder and create the environment:

```powershell
cd C:\path\to\gesture_control
py -3.12 -m venv venv
venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If PowerShell refuses to run the activation script:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

3. Allow desktop apps to use the camera:
   **Settings → Privacy & security → Camera → Let desktop apps access your
   camera**.

Verify the installation:

```bat
python -c "import cv2, mediapipe; print(cv2.__version__, mediapipe.__version__)"
```

#### Arch Linux

Arch’s rolling `python` is newer than MediaPipe supports, so build the
virtualenv with **Python 3.12**. The easiest way is `uv`:

```bash
sudo pacman -S --needed uv ffmpeg playerctl libpulse xdotool
cd ~/Projects/gesture_control

uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

`xdotool` is only needed on X11 and can be skipped on Wayland.

Alternative without `uv`, using the AUR package `python312`:

```bash
yay -S python312
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Verify the installation and camera access:

```bash
.venv/bin/python -c "import cv2, mediapipe; print(cv2.__version__, mediapipe.__version__)"

ls -l /dev/video*
sudo usermod -aG video "$USER"     # then log out and back in
ffmpeg -f v4l2 -i /dev/video0 -frames:v 1 -y /tmp/camera_test.jpg
```

If the last command writes a JPEG, the camera is readable by your user.

#### Debian and Ubuntu

```bash
sudo apt update
sudo apt install python3.12 python3.12-venv ffmpeg playerctl pulseaudio-utils xdotool
cd ~/Projects/gesture_control
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

#### Fedora

```bash
sudo dnf install python3.12 ffmpeg playerctl pulseaudio-utils xdotool
cd ~/Projects/gesture_control
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

#### macOS

```bash
brew install python@3.12 ffmpeg
cd ~/Projects/gesture_control
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> On a headless server install `opencv-python-headless` instead of
> `opencv-contrib-python`, but then no window can open (`--no-show`).

> **Python version:** replace `3.12` with any version in **3.10–3.12** that is
> available on your distribution. Do not use 3.13+. On Windows, `py -3.12`
> uses the Python Launcher; without it, call `python.exe -m venv venv` directly.

### Quick start

```bash
# Control the active media player (default)
.venv/bin/python gesture_control.py

# Built-in player, useful for testing the camera and gestures
.venv/bin/python gesture_control.py --mode internal

# Low-latency preset
.venv/bin/python gesture_control.py --fast
```

Show a gesture to the camera, then press **`q`** or **`Esc`** to quit.

---

## Running

### Windows

With the virtual environment activated:

```bat
cd C:\path\to\gesture_control
venv\Scripts\activate

:: Control Spotify / VLC / browser / any media app (default)
python gesture_control.py

:: Explicitly select the real media player
python gesture_control.py --mode system

:: Built-in player (no external app required)
python gesture_control.py --mode internal

:: Auto: system media keys if possible, otherwise the internal player
python gesture_control.py --mode auto

:: Demo without a camera
python gesture_control.py --source output\hand_loop.mp4 --loop --mode internal

:: Simulate gestures without touching the OS
python gesture_control.py --dry-run
```

You can also double-click the launchers, which activate `venv` for you:

| File | What it does |
|---|---|
| `run_control_player.bat` | Camera + real media control (`--mode system`) |
| `run_demo.bat` | Camera + internal player (`--mode internal`) |

### Linux

```bash
cd ~/Projects/gesture_control

# Real player through playerctl / pactl (default)
.venv/bin/python gesture_control.py

# Explicitly select the real media player
.venv/bin/python gesture_control.py --mode system

# Built-in player (no external app required)
.venv/bin/python gesture_control.py --mode internal

# Auto: system tools if available, otherwise internal
.venv/bin/python gesture_control.py --mode auto

# Choose another camera or a video file
.venv/bin/python gesture_control.py --source 1 --mode internal
.venv/bin/python gesture_control.py --source ~/Videos/demo.mp4 --loop --mode internal

# Simulate gestures without touching the OS
.venv/bin/python gesture_control.py --dry-run
```

Check the Linux back ends before using `--mode system`:

```bash
playerctl -l            # list MPRIS players
playerctl status        # playing / paused
pactl info              # PulseAudio or PipeWire-Pulse reachable?
```

If `playerctl -l` prints nothing, start Spotify, VLC, MPV or a browser tab with
audio first. With several players, choose one explicitly:

```bash
playerctl --player=spotify status
```

The helper scripts activate `.venv` automatically:

```bash
./run_demo.sh      # internal player
./run_system.sh    # real media control
./run_tests.sh     # unit tests
```

**Wayland note:** OpenCV uses the X11 (XWayland) window backend. The
application works normally under Wayland; the
`qt.qpa.plugin: Could not find the Qt platform plugin "wayland"` warning is
harmless. On tiling compositors (Hyprland, sway) the window floats
automatically because it has a fixed size; use `--fullscreen` if you prefer.

### Controller modes

| Mode | Behaviour |
|---|---|
| `system` (default) | Real media keys (Windows), `playerctl`/`pactl` (Linux), AppleScript (macOS) |
| `auto` | Uses the platform back end when its tools exist, otherwise the internal player |
| `internal` | Self-contained OpenCV player; no audio, volume bar is simulated |
| `--dry-run` | Full detection pipeline, actions only logged and recorded |

Start with `--mode internal` to verify the camera and gestures, then switch to
`--mode system` for real playback control.

The preview opens as a **small auto-fitting window** (640 px wide by default) that
matches the camera image exactly — no white bars and no OpenCV toolbar. Change
the size with `--window-size 960x540` (or `--window-size native`), and allow
free resizing with `--resizable`.

Press **`q`** or **`Esc`** to quit. Press **`h`** to toggle the on-screen key
help.

The internal player shows a small picture-in-picture video (or an animated demo
scene) inside the camera view, so the effect of each gesture remains visible
while your hand stays in frame.

### Without a camera

The repository ships sample frames. Turn one into a looping video and feed it
to the real pipeline:

```bash
ffmpeg -loop 1 -i images/sample_input_hand.jpg -t 60 -r 30 \
       -vf "scale=960:640,format=yuv420p" -c:v libx264 -y output/hand_loop.mp4

# Linux
.venv/bin/python gesture_control.py \
  --source output/hand_loop.mp4 --loop --mode internal

# Windows
python gesture_control.py --source output\hand_loop.mp4 --loop --mode internal
```

The window shows the sample hand, the detected skeleton, the HUD, and a
repeating `volume_up` action for as long as it runs.

---

## Platform support

| Action | Windows | Linux | macOS | Internal player |
|---|:---:|:---:|:---:|:---:|
| `play` | ✅ media key | ✅ `playerctl` | ✅ AppleScript | ✅ |
| `pause` | ✅ media key | ✅ `playerctl` | ✅ AppleScript | ✅ |
| `play_pause` | ✅ media key | ✅ `playerctl` | ✅ AppleScript | ✅ |
| `volume_up` | ✅ media key | ✅ `pactl` / `amixer` | ✅ system volume | visual |
| `volume_down` | ✅ media key | ✅ `pactl` / `amixer` | ✅ system volume | visual |
| `mute` | ✅ media key | ✅ `pactl` / `amixer` | ✅ system volume | visual |
| `next_track` | ✅ media key | ✅ `playerctl` | ✅ AppleScript | restart demo |
| `previous_track` | ✅ media key | ✅ `playerctl` | ✅ AppleScript | restart demo |
| `seek_forward` | ✅ arrow key | ✅ `playerctl position` | ✅ AppleScript | +5 s |
| `seek_backward` | ✅ arrow key | ✅ `playerctl position` | ✅ AppleScript | −5 s |

On Linux, use `playerctl` with the player you want to control:

```bash
playerctl --list-all
playerctl --player=spotify status
```

If several players are active, select one explicitly or close the others.

> **Audio note:** the internal player deliberately does not play audio because
> OpenCV cannot decode audio tracks. Its volume bar is a visual simulation.
> Use `--mode system` for real sound.

---

## Configuration

Copy the example and edit it:

```bash
cp config.example.json config.json
```

The program auto-loads `config.json` next to the scripts. You can also pass
`--config path/to/file.json`. Unknown keys are rejected, which catches typos.

```json
{
  "camera": {
    "index": 0,
    "width": 1280,
    "height": 720
  },
  "tracking": {
    "max_hands": 1,
    "model_complexity": 0,
    "min_detection_confidence": 0.6,
    "min_tracking_confidence": 0.6,
    "process_width": 640,
    "mirror": true,
    "smoothing": true,
    "smoothing_min_cutoff": 1.0,
    "smoothing_beta": 0.02
  },
  "gestures": {
    "stable_frames": 5,
    "min_hold_s": 0.12,
    "repeat_interval_s": 0.3,
    "release_hold_s": 0.5,
    "warmup_s": 0.5,
    "pinch_threshold": 0.32
  },
  "swipe": {
    "enabled": true,
    "min_distance": 0.18,
    "max_duration_s": 0.45,
    "cooldown_s": 0.8,
    "axis_ratio": 1.6,
    "gestures": ["l_shape"],
    "actions": {"left": "seek_backward", "right": "seek_forward"}
  },
  "actions": {
    "open_palm": "pause",
    "peace": "play",
    "thumbs_up": "volume_up",
    "thumbs_down": "volume_down",
    "fist": "",
    "pointing": "next_track",
    "three": "previous_track",
    "ok_sign": "play_pause",
    "l_shape": "",
    "rock": "",
    "pinch": "",
    "unknown": ""
  },
  "repeatable_actions": ["volume_up", "volume_down"],
  "display": {
    "show_landmarks": true,
    "show_fps": true,
    "show_help": false,
    "hud": true,
    "window_width": 640,
    "window_height": 0
  }
}
```

### Important settings

| Key | Meaning |
|---|---|
| `process_width` | Downscale frames before MediaPipe. Lower is faster; higher is more accurate on small hands. `0` disables. |
| `stable_frames` / `min_hold_s` | How long a gesture must be held. Raise them if actions trigger accidentally. |
| `repeat_interval_s` | How often held volume gestures repeat. |
| `release_hold_s` | How long the last gesture survives a dropped hand frame. |
| `warmup_s` | Ignore gestures for this long after start-up while MediaPipe locks on. |
| `pinch_threshold` | Thumb-tip to index-tip distance (relative to palm) considered a pinch. |
| `smoothing_min_cutoff` | Lower means steadier but laggier landmarks. |
| `smoothing_beta` | Higher means less lag during fast movement. |
| `max_hands` | 1 or 2. With two hands the largest palm is used for gestures. |
| `window_width` / `window_height` | Preview window size. `0` means native frame size; height `0` keeps the aspect ratio (default `640x0`). |
| `actions` | Remap any gesture to any supported action; use `""` to disable. |
| `repeatable_actions` | Actions that keep firing while the gesture is held. |

---

## Command-line reference

| Option | Description |
|---|---|
| `--source 0` | Camera index or path to a video file |
| `--mode auto\|system\|internal` | Controller selection (default `system`) |
| `--video FILE` | Video for the internal player |
| `--config FILE` | JSON configuration |
| `--save FILE` | Write annotated frames to an MP4 |
| `--no-show` | Headless mode (no window) |
| `--max-frames N` | Stop after N frames |
| `--loop` | Restart video sources when they reach the end |
| `--width N` / `--height N` | Camera capture resolution |
| `--process-width N` | MediaPipe input width (`0` = native) |
| `--fast` | Low-latency preset: 480 px input, 3-frame confirmation, 50 ms hold |
| `--two-hands` | Track up to two hands |
| `--no-mirror` | Disable horizontal mirroring |
| `--no-smoothing` | Disable One Euro smoothing |
| `--no-landmarks` | Hide the hand skeleton |
| `--no-hud` | Hide the HUD |
| `--fullscreen` | Full-screen window |
| `--window-size WxH` | Preview window size, for example `800x450`, `800` (auto height) or `native` |
| `--resizable` | Allow resizing (otherwise the window auto-fits the image) |
| `--dry-run` | Simulate actions, never touch the OS |
| `--log-level DEBUG\|INFO\|WARNING\|ERROR` | Console log level |
| `--log-file FILE` | Also write logs to a file |
| `--list-gestures` | Print gestures and default actions |
| `--list-actions` | Print supported actions |
| `--print-config` | Print the effective configuration |
| `--version` | Print the version |

### Keyboard shortcuts

| Key | Action |
|---|---|
| `q` / `Esc` | Quit |
| `d` | Toggle debug details (candidate gesture, progress) |
| `h` | Toggle key help |
| `r` | Reset stabilizer, dispatcher and swipe state |
| `s` | Save a snapshot to `snapshots/` |
| `Space` | Toggle play/pause on the controller |

---

## How it works

```
┌──────────────┐   ┌──────────────────┐   ┌──────────────────┐
│ Camera / file│──▶│ Resize & mirror  │──▶│ MediaPipe Hands  │
└──────────────┘   └──────────────────┘   └────────┬─────────┘
                                                   │ 21 landmarks
                                                   ▼
                                          ┌──────────────────┐
                                          │ One Euro filter  │
                                          └────────┬─────────┘
                                                   ▼
                                    ┌────────────────────────────┐
                                    │ Geometry: finger angles,   │
                                    │ palm size, pinch distance  │
                                    └──────────────┬─────────────┘
                                                   ▼
                                    ┌────────────────────────────┐
                                    │ Gesture classifier         │
                                    │ (open_palm, peace, …)      │
                                    └──────────────┬─────────────┘
                                                   ▼
                              ┌──────────────────────────────────────┐
                              │ Stabilizer: frames + min hold time   │
                              └──────────────────┬───────────────────┘
                                                 ▼
                              ┌──────────────────────────────────────┐
                              │ Dispatcher: one-shot / repeatable    │
                              └──────────────────┬───────────────────┘
                                                 ▼
                     ┌──────────────────────────────────────────────┐
                     │ Controller: media keys / MPRIS / player / HUD│
                     └──────────────────────────────────────────────┘
```

1. **Capture** — `cv2.VideoCapture` reads the camera or a video file.
2. **Preprocess** — optionally mirror the frame and downscale it for tracking.
3. **Landmarks** — MediaPipe returns 21 normalised points per hand.
4. **Smoothing** — a One Euro filter per coordinate removes jitter while
   preserving fast motion.
5. **Geometry** — `finger_states` computes joint angles and normalised
   distances, producing a boolean state for every finger.
6. **Classification** — `classify_gesture` maps finger states to a pose name.
7. **Stabilisation** — a gesture must be seen for `stable_frames` consecutive
   frames and held for `min_hold_s`; short detection dropouts are tolerated via
   `release_hold_s`.
8. **Dispatch** — one-shot actions fire once per confirmation; repeatable
   actions (volume) fire every `repeat_interval_s`.
9. **Execute** — the selected controller performs the action and updates state.
10. **Render** — the skeleton and HUD are drawn; optional MP4 recording and
    snapshots are handled here.

### One Euro filter

For each coordinate, the filter estimates the signal derivative and adapts its
cutoff frequency:

```
cutoff = min_cutoff + beta * |dx/dt|
alpha  = 1 / (1 + (1 / (2π · cutoff)) / dt)
y      = alpha · x + (1 − alpha) · y_previous
```

When the hand is still, `|dx/dt|` is small, the cutoff is low and the signal is
smooth. During a fast swipe, the cutoff rises and the lag almost disappears.
This is the same family of filters used in interactive pen and touch tracking.

### Swipe detection

`SwipeDetector` keeps a short timestamped history of the palm centre. It looks
for a displacement larger than `min_distance` within `max_duration_s`, requires
the motion to be mostly horizontal, and clears its history after emitting an
event. A cooldown prevents a single physical swipe from firing twice.

Hold the **L-shape** gesture and move your palm quickly left or right:

- swipe **right** → seek forward,
- swipe **left** → seek backward.

Because the camera view is mirrored, the gesture follows what you see on screen:
move your hand to the right side of the preview to seek forward.

---

## Project structure

```
gesture_control/
├── gesture_control.py      CLI entry point; camera loop and orchestration
├── gesture_logic.py        Pure geometry: finger states, classifier, swipes
├── gesture_engine.py       Gesture stabilizer + action dispatcher
├── smoothing.py            One Euro filter + landmark smoother
├── gestures.py             MediaPipe wrapper, skeleton rendering
├── controllers.py          Windows / Linux / macOS / internal / dry-run players
├── config.py               Typed JSON configuration
├── hud.py                  On-screen heads-up display
├── config.example.json     Full configuration example
├── requirements.txt        Runtime dependencies
├── pyproject.toml          Package metadata, Ruff and pytest settings
├── tests/
│   ├── synthetic.py        Synthetic 21-landmark hand poses
│   ├── test_gesture_logic.py
│   ├── test_engine.py
│   └── test_config.py
├── images/                 Banner, demo GIF, screenshots, sample frames
├── output/                 Demo video and recorded sessions
├── run_demo.bat/.sh        Double-click / run: internal player demo
├── run_control_player.bat  Double-click: system media control
├── run_system.sh           Linux/macOS: system media control
└── run_tests.sh            Run the unit tests
```

The code is split so that the interesting logic is **independent of the
camera**: `gesture_logic`, `gesture_engine` and `smoothing` import only the
standard library.

---

## Testing

The tests do **not** need a camera, OpenCV or MediaPipe:

```bash
# Linux / macOS
.venv/bin/python -m unittest discover -s tests -v
./run_tests.sh

# Windows (venv activated)
python -m unittest discover -s tests -v
```

`pytest` also works if you installed the dev extras.

Coverage includes:

- every gesture class, including thumbs down via a 180° rotated hand,
- rotation and scale invariance,
- aspect-ratio correction,
- finger-state extraction,
- gesture stabilizer timing and dropout handling,
- one-shot vs repeatable action dispatch,
- One Euro filter convergence and step response,
- landmark smoother noise reduction and reset-on-gap,
- swipe left/right, slow/vertical rejection and cooldown.

Expected result: **65 tests passing**.

The synthetic hand generator in `tests/synthetic.py` builds all 21 landmarks for
any finger/thumb configuration, which makes new gesture rules easy to test
without recording video.

---

## Performance tips

- Start with `--fast` for the lowest latency (480 px tracking input, 3-frame
  confirmation, 50 ms hold, quicker volume repeats).
- On a webcam, add `--width 640 --height 480`; capture resolution has a bigger
  effect than the window size.
- `model_complexity=0` is the fast CPU model; keep it for laptops.
- Lower `process_width` (for example `480`) if FPS is low.
- Keep `max_hands=1` unless you need two hands; each extra hand costs time.
- Close video calls and browser tabs that hold the camera or CPU.
- Light your hand from the front; avoid a bright window behind you.
- Keep the hand within the frame and roughly 40–100 cm from the camera.
- On Linux, `opencv-python-headless` + `--no-show` is fastest for batch jobs.
- Use `--log-level WARNING` to reduce console overhead in long runs.

---

## Troubleshooting

| Problem | Solution |
|---|---|
| `No module named cv2` / `mediapipe` | Activate the venv (`.venv\Scripts\activate` on Windows, `source .venv/bin/activate` on Linux) and run `pip install -r requirements.txt` |
| `Could not find a version that satisfies mediapipe` | Use Python 3.10–3.12; MediaPipe does not support 3.13+ |
| `module 'mediapipe' has no attribute 'solutions'` | A newer MediaPipe is installed. Run `pip install 'mediapipe==0.10.21'` (the version pinned in `requirements.txt`) |
| `externally-managed-environment` (Arch/Fedora) | Do not use system `pip`; create the venv exactly as shown in [Installation](#installation) |
| MediaPipe install fails on Arch (`python 3.14`) | Create the venv with `uv venv --python 3.12 .venv`, or install AUR `python312` |
| `Permission denied` opening `/dev/video0` | `sudo usermod -aG video "$USER"`, then log out and back in |
| Camera opens but the window is black | Another app is using the camera; close it (`fuser -v /dev/video0`) or try `--source 1` |
| `qt.qpa.plugin: Could not find the Qt platform plugin "wayland"` | Harmless: OpenCV falls back to XWayland. Install `qt5-wayland` if you want native Wayland |
| Window is too big / has white bars | The default is a small auto-fitting window. Use `--window-size 720x480` (or `native`). With `--resizable`, tiling compositors may add empty space — float it or use `--fullscreen` |
| Hand is not detected | Improve front lighting, bring the hand closer, keep it inside the frame |
| Gesture triggers too easily | Increase `stable_frames` / `min_hold_s` in `config.json` |
| Accidental mute | `fist` is unmapped by default; check `actions` in `config.json` and raise `stable_frames` |
| Too slow / laggy | Run with `--fast`, or lower `process_width` and `stable_frames` |
| Gesture feels slow | Lower `stable_frames`, raise `smoothing_beta`, raise `process_width` |
| Volume keys do nothing (Windows) | Some players ignore media keys; try `--mode internal` to verify the pipeline |
| Linux actions do nothing | Install `playerctl`; check `playerctl status`; install `pactl` for volume |
| `playerctl -l` prints nothing | Start a media player or a browser tab with audio, then retry |
| Linux cannot find a back end | Install `playerctl` or `xdotool`; otherwise the internal player is used |
| No sound on Linux with PipeWire | Install `pipewire-pulse` so `pactl` can talk to the sound server |
| Swipe fires twice | Increase `swipe.cooldown_s` or `swipe.min_distance` |
| Text looks like `?????` | All UI text is English by design; OpenCV cannot render non-Latin glyphs |
| FPS is low | Lower `process_width`, close other apps, use `model_complexity=0` |
| No audio in the internal player | Expected: OpenCV has no audio; use `--mode system` |

---

## Design decisions and limitations

**Why MediaPipe instead of a trained model?**
MediaPipe provides accurate 21-point hand landmarks in real time on a CPU with
no dataset or training. The project’s contribution is the geometry, temporal
logic, control layer and UX — not a new detector.

**Why angle-based finger rules?**
They keep working when the hand rotates, unlike `y` comparisons, and they are
explainable and easy to unit-test.

**Why a separate stabilizer and dispatcher?**
They solve different problems. Stabilisation decides *when a gesture is real*;
dispatching decides *when an action should fire* and whether it repeats. Keeping
them separate makes both testable and configurable.

**Limitations**

- The classifier uses a single 2D camera; severe self-occlusion can confuse it.
- Thumbs up/down use screen-space direction, which matches user expectation but
  is not rotation-invariant by design.
- The internal player has no audio (OpenCV limitation).
- Linux media control depends on external tools (`playerctl`, `pactl`).
- macOS control is best-effort and targets Music/Spotify.
- MediaPipe support lags new Python releases.

---

## Roadmap

- Optional MediaPipe Tasks (`hand_landmarker`) backend for newer releases.
- Two-hand chords (for example both palms open = fullscreen).
- Continuous pinch-to-seek scrubbing.
- Custom gesture recording and nearest-neighbour matching.
- Tkinter/Qt settings window.
- ONNX Runtime backend for GPUs.

---

## References

- MediaPipe Hands: <https://developers.google.com/mediapipe/solutions/vision/hand_landmarker>
- Zhang, F. et al. (2020). *MediaPipe Hands: On-device Real-time Hand Tracking.*
  CVPR Workshop.
- Casiez, G., Roussel, N., & Vogel, D. (2012). *1€ Filter: A Simple Speed-based
  Low-pass Filter for Noisy Input in Interactive Systems.* CHI.
- OpenCV documentation: <https://docs.opencv.org/4.x/>
- `playerctl`: <https://github.com/altdesktop/playerctl>
