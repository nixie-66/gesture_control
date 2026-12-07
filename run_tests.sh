#!/usr/bin/env bash
# Run the dependency-free unit tests (no camera, OpenCV or MediaPipe needed).
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m unittest discover -s tests -v
