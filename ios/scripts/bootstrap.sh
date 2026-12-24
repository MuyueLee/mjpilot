#!/bin/bash
# 一键准备 iOS 开发环境（不需要 sudo，不依赖 xcodebuild / xcrun）：
#   1. 下载/校验 Python-Apple-support 3.12-b15（CPython 3.12.10）到 .toolchain/
#   2. 同步 Build/Python.xcframework（Xcode 工程引用）与 Build/Resources（主机预览/测试用）
#   3. 生成 ios/MJPilot.xcodeproj（需要 Ruby xcodeproj gem；工程文件已随包提供，可跳过）
#
# 用法：bash ios/scripts/bootstrap.sh
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "${HANDOFF}/ios/spike/scripts/env.sh"

echo "== [1/3] Python-Apple-support 3.12-b15 (CPython 3.12.10) =="
bash "${HANDOFF}/ios/scripts/fetch_python_apple_support.sh"

echo "== [2/3] stage resources for Xcode project + mac host preview =="
mkdir -p "${HANDOFF}/ios/Build/Resources/app" "${HANDOFF}/ios/Build/Resources/Tiles"
rsync -a --delete "${HANDOFF}/.toolchain/dist/ios/Python.xcframework/" "${HANDOFF}/ios/Build/Python.xcframework/"
rsync -a --delete "${HANDOFF}/assets/tiles-v1/individual/" "${HANDOFF}/ios/Build/Resources/Tiles/"
bash "${HANDOFF}/ios/spike/scripts/stage_app_resources.sh" "${HANDOFF}/ios/Build/Resources/app"

echo "== [3/3] Xcode project (MJPilot.xcodeproj) =="
if ruby -e 'require "xcodeproj"' >/dev/null 2>&1; then
  ruby "${HANDOFF}/ios/scripts/gen_xcodeproj.rb"
else
  echo "提示：未安装 xcodeproj gem，跳过生成；随包已带 ios/MJPilot.xcodeproj。"
  echo "     如需重新生成：gem install --user-install xcodeproj -v 1.25.1 && ruby ios/scripts/gen_xcodeproj.rb"
fi
chmod +x "${HANDOFF}/ios/scripts/"*.sh "${HANDOFF}/ios/scripts/"*.py 2>/dev/null || true
echo "bootstrap done."
echo "  Xcode:        open ios/MJPilot.xcodeproj（需已接受 Xcode 许可；真机/Archive 需在 Signing 选 Team）"
echo "  host preview: ios/scripts/build_host_preview.sh && ios/scripts/render_screenshots.sh"
echo "  direct build: ios/scripts/build_ios_app.sh all   # 无 xcodebuild 的 ad-hoc 构建"
