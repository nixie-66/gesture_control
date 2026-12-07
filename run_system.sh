#!/usr/bin/env bash
# Control the active media player through playerctl / pactl / xdotool.
set -euo pipefail
cd "$(dirname "$0")"

if [[ -d .venv ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
elif [[ -d venv ]]; then
  # shellcheck disable=SC1091
  source venv/bin/activate
fi

exec python3 gesture_control.py --mode system "$@"
