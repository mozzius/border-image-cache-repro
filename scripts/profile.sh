#!/usr/bin/env bash
# Usage: scripts/profile.sh <simulator-udid> <output.trace> [mounts]
#
# Launches the Release simulator build under Time Profiler with -autoMount, so
# the list mounts/unmounts on its own, then prints the per-mount breakdown.
set -euo pipefail

UDID=$1
OUT=$2
MOUNTS=${3:-5}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
APP="$ROOT/ReproducerApp/ios/build/Build/Products/Release-iphonesimulator/ReproducerApp.app"

xcrun simctl terminate "$UDID" org.reactjs.native.example.ReproducerApp 2>/dev/null || true
# xctrace --launch runs whatever build is installed, so install this one first.
xcrun simctl install "$UDID" "$APP"
# The app waits 5s before the first mount, then takes 2.5s per mount/unmount.
xcrun xctrace record --template 'Time Profiler' --device "$UDID" \
  --time-limit "$((8 + MOUNTS * 3))s" --output "$OUT" \
  --launch -- "$APP" -autoMount "$MOUNTS"
python3 "$ROOT/scripts/measure.py" "$OUT" "$MOUNTS"
