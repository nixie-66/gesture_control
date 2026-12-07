#!/usr/bin/env bash
# Launch the built-in player demo (no external media player required).
set -euo pipefail
cd "$(dirname "$0")"

if [[ -d .venv ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
elif [[ -d venv ]]; then
  # shellcheck disable=SC1091
  source venv/bin/activate
fi

exec python3 gesture_control.py --mode internal "$@"
