#!/usr/bin/env bash
# 把主仓库的 Python 内核同步进安卓工程（单一真源 = ../mjpilot）。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
DST="$HERE/app/src/main/python/mjpilot"
rm -rf "$DST"
mkdir -p "$DST"
cp "$ROOT/mjpilot/__init__.py" "$ROOT/mjpilot/android_bridge.py" "$ROOT/mjpilot/android_online.py" "$DST/"
cp -r "$ROOT/mjpilot/core" "$ROOT/mjpilot/agents" "$ROOT/mjpilot/net" "$DST/"
find "$DST" -name '__pycache__' -prune -exec rm -rf {} +
find "$DST" -name '*.py' | wc -l
