#!/bin/bash
# 构建真正的原生 iOS App（MJPilot.app）：SwiftUI 视图 + 内嵌 CPython 3.12 + mjpilot 核心。
#
# 不依赖 xcodebuild / xcrun（本机 Xcode 许可未接受）；直接调用 Xcode toolchain 的 clang/swiftc，
# 并复用 Python-Apple-support 的官方资源布局（动态 Python.framework + stdlib + 12 个扩展框架）。
#
# 产物：
#   ios/Build/iOS/device/MJPilot.app      iphoneos arm64（ad-hoc 签名，真机/上架需重签）
#   ios/Build/iOS/simulator/MJPilot.app   iphonesimulator arm64（ad-hoc 签名，可在模拟器运行）
#
# 用法：build_ios_app.sh [device|simulator|all]
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$HANDOFF/ios/spike/scripts/env.sh"

MODE="${1:-all}"
MIN="${IOS_APP_MIN:-14.0}"
OUT_ROOT="${HANDOFF}/ios/Build/iOS"
EV="${HANDOFF}/docs/ios/evidence/ios-app"
APP_SRC="${HANDOFF}/ios/MJPilot"
TILES_SRC="${HANDOFF}/assets/tiles-v1/individual"
mkdir -p "${EV}" "${OUT_ROOT}"

if [ ! -x "${TOOLCHAIN}/dist/macos/Python.xcframework/macos-arm64_x86_64/Python.framework/Python" ]; then
  echo "ERROR: 缺少 Python-Apple-support；先运行 ios/scripts/fetch_python_apple_support.sh" >&2
  exit 1
fi

SOURCES=()
while IFS= read -r f; do SOURCES+=("$f"); done < <(find "${APP_SRC}" -name '*.swift' | sort)

build_one() {
  local kind="$1" slice target sdk obj app label
  if [ "${kind}" = "device" ]; then
    slice="${IOS_SLICE}"; target="arm64-apple-ios${MIN}"; sdk="${IPHONEOS_SDK}"
    obj="${OUT_ROOT}/device/MJPilot_embed.o"; app="${OUT_ROOT}/device/MJPilot.app"; label="iphoneos-arm64"
  else
    slice="${SIM_SLICE}"; target="arm64-apple-ios${MIN}-simulator"; sdk="${IPHONESIM_SDK}"
    obj="${OUT_ROOT}/simulator/MJPilot_embed.o"; app="${OUT_ROOT}/simulator/MJPilot.app"; label="iphonesimulator-arm64"
  fi
  local log="${EV}/${kind}-build.log"
  : > "${log}"
  echo "=== build ${label} (${app})" | tee -a "${log}"
  mkdir -p "$(dirname "${obj}")" "$(dirname "${app}")"

  echo "--- [1/5] stage Python runtime + mjpilot app resources" | tee -a "${log}"
  # 复用 Gate 的打包器：Python.framework、裁剪 stdlib、12 个扩展框架、app/mjpilot+vectors；Info.plist 随后覆盖。
  # build_ios_bundle.py 校验的是 Gate 的 Info.plist（MinimumOSVersion=13.0）；App 自己的 Info.plist 在第 4 步覆盖。
  "${PYTHON}" "${SPIKE_DIR}/scripts/build_ios_bundle.py" --slice "${kind}" --out "${app}" --minos "13.0" 2>&1 | tee -a "${log}"

  echo "--- [2/5] clang: mjpilot_embed.c" | tee -a "${log}"
  "${CC}" -target "${target}" -isysroot "${sdk}" -O2 -g0 -Wall -Wextra -Wno-unused-parameter -fPIC \
    -I "${slice}/Python.framework/Headers" \
    -c "${APP_SRC}/Native/mjpilot_embed.c" -o "${obj}" 2>&1 | tee -a "${log}"

  echo "--- [3/5] swiftc: MJPilot.app (SwiftUI + embedded bridge)" | tee -a "${log}"
  "${SWIFTC}" -swift-version 5 -O -parse-as-library \
    -target "${target}" -sdk "${sdk}" \
    -import-objc-header "${APP_SRC}/Native/MJPilot-Bridging-Header.h" \
    "${SOURCES[@]}" "${obj}" \
    -F "${slice}" -framework Python -framework SwiftUI -framework UIKit \
    -framework Foundation -framework CoreGraphics -framework ImageIO \
    -Xlinker -rpath -Xlinker @executable_path/Frameworks \
    -o "${app}/MJPilot" 2>&1 | tee -a "${log}"

  echo "--- [4/5] Info.plist + tiles" | tee -a "${log}"
  cp "${APP_SRC}/Resources/Info.plist" "${app}/Info.plist"
  # Xcode 通常会把下面这些平台字段注入 Info.plist；直接 toolchain 构建时手动补齐，便于模拟器/设备识别。
  local platform_name dtsdk sdk_ver
  if [ "${kind}" = "device" ]; then
    platform_name="iPhoneOS"
  else
    platform_name="iPhoneSimulator"
  fi
  # 从实际 -sdk 路径取版本（iPhoneOS27.3.sdk → 27.3），避免与 runner 的 SDK 版本不一致。
  sdk_ver="$(basename "${sdk}" .sdk)"
  sdk_ver="${sdk_ver#iPhoneOS}"
  sdk_ver="${sdk_ver#iPhoneSimulator}"
  dtsdk="$(printf '%s' "${platform_name}" | tr '[:upper:]' '[:lower:]')${sdk_ver}"
  /usr/libexec/PlistBuddy -c "Add :CFBundleSupportedPlatforms array" -c "Add :CFBundleSupportedPlatforms:0 string ${platform_name}" "${app}/Info.plist"
  /usr/libexec/PlistBuddy -c "Add :DTPlatformName string ${platform_name}" "${app}/Info.plist"
  /usr/libexec/PlistBuddy -c "Add :DTSDKName string ${dtsdk}" "${app}/Info.plist"
  /usr/libexec/PlistBuddy -c "Add :DTPlatformVersion string ${sdk_ver}" "${app}/Info.plist"
  # 扩展框架的 bundle id 跟随 App 前缀（Python.framework 保持 org.python.python）。
  for pl in "${app}"/Frameworks/*.framework/Info.plist; do
    local bid
    bid="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleIdentifier' "${pl}" 2>/dev/null || true)"
    case "${bid}" in
      com.mjpilot.gate.ext.*)
        /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.mjpilot.ios.ext.${bid#com.mjpilot.gate.ext.}" "${pl}"
        ;;
    esac
  done
  rm -rf "${app}/Tiles"
  mkdir -p "${app}/Tiles"
  cp "${TILES_SRC}"/*.png "${app}/Tiles/"
  /usr/bin/plutil -lint "${app}/Info.plist" | tee -a "${log}"

  echo "--- [5/5] ad-hoc sign nested frameworks + app (真机/上架需 Apple 证书重签)" | tee -a "${log}"
  for fw in "${app}"/Frameworks/*.framework; do
    /usr/bin/codesign --force --sign - --timestamp=none "${fw}" 2>&1 | tee -a "${log}"
  done
  /usr/bin/codesign --force --sign - --timestamp=none "${app}" 2>&1 | tee -a "${log}"
  /usr/bin/codesign --verify --deep --strict --verbose=1 "${app}" 2>&1 | tee -a "${log}"

  echo "--- built ${app}/MJPilot ($(stat -f%z "${app}/MJPilot") bytes), bundle $(du -sh "${app}" | awk '{print $1}')" | tee -a "${log}"
}

if [ "${MODE}" = "device" ] || [ "${MODE}" = "all" ]; then build_one device; fi
if [ "${MODE}" = "simulator" ] || [ "${MODE}" = "all" ]; then build_one simulator; fi
echo "IOS APP BUILD OK"
