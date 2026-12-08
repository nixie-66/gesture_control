<p align="center">
  <img src="images/banner.png" alt="Hand Gesture Media Control — tracked hand and media player interface" width="100%">
</p>

<h1 align="center">Hand Gesture Media Control</h1>

<p align="center">
  Control music and video with hand gestures, using MediaPipe Hands and OpenCV.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%E2%80%933.12-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10 to 3.12">
  <img src="https://img.shields.io/badge/MediaPipe-0.10.21-00A67E?style=flat-square" alt="MediaPipe 0.10.21">
  <img src="https://img.shields.io/badge/OpenCV-4.x-5C3EE8?style=flat-square&logo=opencv&logoColor=white" alt="OpenCV 4.x">
  <img src="https://img.shields.io/badge/tests-65%20passing-2EA043?style=flat-square" alt="65 tests passing">
  <img src="https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-0B1220?style=flat-square" alt="Windows, Linux and macOS">
</p>

---

## Overview

Hold a pose in front of the webcam to play, pause, change the volume, skip
tracks, or seek. Detection is smoothed and debounced, so gestures fire
reliably without flicker. Everything runs locally.

Supported by Windows, Linux, and macOS, with a built-in player for demos and a
dry-run mode for testing.

## Features

- 11 hand gestures plus left/right swipes for seeking.
- Rotation- and scale-invariant geometry — works when the hand is tilted.
- One Euro smoothing and frame/time-based stabilisation.
- Real media control: Windows media keys, `playerctl`/`pactl` on Linux,
  AppleScript on macOS.
- Self-contained OpenCV player and `--dry-run` mode.
- Typed JSON configuration, HUD, snapshots, and video recording.
- Small auto-fitting preview window and a `--fast` low-latency preset.
- 65 unit tests that need no camera, OpenCV, or MediaPipe.

## Gesture guide

| Gesture | Pose | Default action |
|:--|:--|:--|
| ✋ `open_palm` | All five fingers spread | ⏸️ Pause |
| ✌️ `peace` | Index and middle finger up | ▶️ Play |
| ✊ `fist` | Closed hand | — *(unmapped by default)* |
| 👍 `thumbs_up` | Thumb up, other fingers closed | 🔊 Volume up |
| 👎 `thumbs_down` | Thumb down, other fingers closed | 🔉 Volume down |
| ☝️ `pointing` | Index finger only | ⏭️ Next track |
| 3️⃣ `three` | Index, middle and ring finger up | ⏮️ Previous track |
| 👌 `ok_sign` | Thumb and index touch | ⏯️ Play / pause |
| 🅻 `l_shape` | Thumb and index form an L | ↔️ Swipe to seek |
| 🤟 `rock` | Index and pinky up | — *(remappable)* |
| 🤏 `pinch` | Thumb and index pinch | — *(remappable)* |

Remap any gesture in `config.json`. A closed fist is intentionally unmapped to
avoid accidental mutes; set `"fist": "mute"` to enable it.

## Requirements

- A webcam, or a video file.
- **Python 3.10–3.12.** MediaPipe does not support 3.13+ yet.
- **MediaPipe 0.10.21** — newer versions removed the `mp.solutions` API.
- Optional on Linux: `playerctl`, `pactl` or `amixer`, and `xdotool` (X11).

## Installation

### Windows

```powershell
py -3.12 -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

Allow camera access in **Settings → Privacy & security → Camera**.

### Arch Linux

```bash
sudo pacman -S --needed uv ffmpeg playerctl libpulse
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### Debian, Ubuntu, Fedora

```bash
# Debian / Ubuntu
sudo apt install python3.12 python3.12-venv playerctl pulseaudio-utils

# Fedora
sudo dnf install python3.12 playerctl pulseaudio-utils

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### macOS

```bash
brew install python@3.12
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Running

```bash
# Control the active media player (default)
.venv/bin/python gesture_control.py

# Built-in player, no external app required
.venv/bin/python gesture_control.py --mode internal

# Lowest latency
.venv/bin/python gesture_control.py --fast

# Control a video file instead of the camera
.venv/bin/python gesture_control.py --source video.mp4 --loop --mode internal
```

On Windows, activate the environment and run `python gesture_control.py` with
the same options.

Press **`q`** or **`Esc`** to quit, **`h`** for key help.

### Controller modes

| Mode | Behaviour |
|---|---|
| `system` (default) | Real media keys / `playerctl` / AppleScript |
| `auto` | System control when available, otherwise the internal player |
| `internal` | Built-in OpenCV player; volume is visual only |
| `--dry-run` | Detect gestures, log actions, never touch the OS |

The preview is a small auto-fitting window (640 px wide by default). Change it
with `--window-size 960x540`, or use `--fullscreen`.

### Linux media control

```bash
playerctl -l          # list players
playerctl status      # playing or paused
pactl info            # check the sound server
```

If `playerctl -l` is empty, start a media player or a browser tab with audio
first. With several players, select one with
`playerctl --player=spotify status`.

## Configuration

```bash
cp config.example.json config.json
```

`config.json` is loaded automatically. Unknown keys are rejected, which catches
typos.

| Key | Meaning |
|---|---|
| `process_width` | MediaPipe input width; lower is faster, `0` disables scaling |
| `stable_frames` / `min_hold_s` | How long a gesture must be held |
| `repeat_interval_s` | How often held volume gestures repeat |
| `window_width` / `window_height` | Preview size; height `0` keeps the aspect ratio |
| `actions` | Remap or disable gestures (`""` disables) |
| `smoothing_min_cutoff` / `smoothing_beta` | Steadiness versus responsiveness |

The full annotated example is in [`config.example.json`](config.example.json).

## Command-line reference

| Option | Description |
|---|---|
| `--source 0` | Camera index or video file |
| `--mode auto\|system\|internal` | Controller selection (default `system`) |
| `--config FILE` | JSON configuration |
| `--save FILE` | Write annotated frames to MP4 |
| `--no-show` | Headless mode |
| `--loop` | Restart video sources at the end |
| `--width` / `--height` | Camera capture resolution |
| `--process-width N` | MediaPipe input width (`0` = native) |
| `--fast` | Low-latency preset |
| `--window-size WxH` | Window size (`800x450`, `800`, or `native`) |
| `--fullscreen` | Full-screen window |
| `--dry-run` | Simulate actions without touching the OS |
| `--list-gestures` / `--list-actions` | Print the gesture and action maps |
| `--print-config` | Print the effective configuration |
| `--help` | All options |

Keyboard: `q`/`Esc` quit, `d` debug, `h` help, `r` reset, `s` snapshot,
`Space` play/pause.

## How it works

```
camera → mirror/resize → MediaPipe landmarks → One Euro smoothing
       → finger angles → gesture classifier → stabiliser → dispatcher
       → controller + HUD
```

1. MediaPipe returns 21 landmarks per hand.
2. Landmarks are smoothed with a One Euro filter.
3. Joint angles and palm-normalised distances classify the pose.
4. A gesture must be stable for N frames and a minimum time.
5. The dispatcher fires one-shot or repeatable actions to the selected
   controller.

## Testing

No camera or heavy dependencies required:

```bash
.venv/bin/python -m unittest discover -s tests -v
./run_tests.sh
```

Expected result: **65 tests passing**.

## Troubleshooting

| Problem | Solution |
|---|---|
| `No module named cv2` / `mediapipe` | Activate the virtual environment and reinstall `requirements.txt` |
| `mediapipe has no attribute 'solutions'` | Install the pinned version: `pip install 'mediapipe==0.10.21'` |
| No MediaPipe wheel found | Use Python 3.10–3.12, not 3.13+ |
| Camera window is black | Close other apps using the camera; try `--source 1` |
| `Permission denied` for `/dev/video0` | `sudo usermod -aG video "$USER"`, then log in again |
| Hand is not detected | Improve front lighting, move closer, keep the hand in frame |
| Triggers too easily | Increase `stable_frames` and `min_hold_s` |
| Linux actions do nothing | Start a player and check `playerctl status`; install `pactl` for volume |
| No sound with the internal player | Expected — OpenCV has no audio; use `--mode system` |

## References

- [MediaPipe Hands](https://developers.google.com/mediapipe/solutions/vision/hand_landmarker)
- [OpenCV](https://docs.opencv.org/4.x/)
- [playerctl](https://github.com/altdesktop/playerctl)
- Casiez, Roussel & Vogel (2012), *1€ Filter*, CHI.
