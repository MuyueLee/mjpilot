#!/bin/bash
# 构建 macOS 主机预览/验证程序 MJPilotPreview（与 iOS App 共用同一份 SwiftUI 视图、AppModel、
# BridgeService 与 C 嵌入层；只把 Python 换成 Python-Apple-support 的 macOS framework）。
#
# 仅用于本机截图与端到端验证；iOS App target 不包含 RenderHarness.swift。
# 不依赖 xcodebuild / xcrun，直接调用 Xcode toolchain。
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$HANDOFF/ios/spike/scripts/env.sh"

OUT="${BUILD}/host-preview"
APP_RES="${HANDOFF}/ios/Build/Resources/app"
TILES="${HANDOFF}/ios/Build/Resources/Tiles"
MAC_SLICE="${TOOLCHAIN}/dist/macos/Python.xcframework/macos-arm64_x86_64"
PY_HOME="${MAC_SLICE}/Python.framework/Versions/3.12"

if [ ! -d "${APP_RES}/mjpilot" ]; then
  mkdir -p "${HANDOFF}/ios/Build/Resources"
  "${HANDOFF}/ios/spike/scripts/stage_app_resources.sh" "${APP_RES}"
fi
if [ ! -f "${TILES}/tile_back.png" ]; then
  mkdir -p "${TILES}"
  rsync -a "${HANDOFF}/assets/tiles-v1/individual/" "${TILES}/"
fi

mkdir -p "${OUT}"
echo "--- [1/3] clang: mjpilot_embed.c (macOS host)"
"${CC}" -target arm64-apple-macos14.0 -isysroot "${MACOS_SDK}" -O2 -g0 -Wall -Wextra -Wno-unused-parameter -fPIC \
  -I "${MAC_SLICE}/Python.framework/Headers" \
  -c "${HANDOFF}/ios/MJPilot/Native/mjpilot_embed.c" -o "${OUT}/mjpilot_embed.o"

echo "--- [2/3] swiftc: App sources + RenderHarness -> ${OUT}/MJPilotPreview"
SOURCES=()
while IFS= read -r f; do SOURCES+=("$f"); done < <(find "${HANDOFF}/ios/MJPilot" -name '*.swift' ! -name 'MJPilotApp.swift' | sort)
"${SWIFTC}" -swift-version 5 -O -parse-as-library \
  -target arm64-apple-macos14.0 -sdk "${MACOS_SDK}" \
  -import-objc-header "${HANDOFF}/ios/MJPilot/Native/MJPilot-Bridging-Header.h" \
  "${SOURCES[@]}" "${HANDOFF}/ios/preview/RenderHarness.swift" "${OUT}/mjpilot_embed.o" \
  -F "${MAC_SLICE}" -framework Python -framework SwiftUI -framework AppKit -framework Foundation \
  -framework CoreGraphics -framework ImageIO \
  -Xlinker -rpath -Xlinker "${MAC_SLICE}" \
  -o "${OUT}/MJPilotPreview"

echo "--- built: ${OUT}/MJPilotPreview ($(stat -f%z "${OUT}/MJPilotPreview") bytes)"
