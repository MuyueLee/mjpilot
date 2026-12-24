#!/bin/bash
# 无 xcodebuild：直接用 Xcode toolchain 的 clang + swiftc 交叉编译 MjpilotGate.app（iphoneos arm64 / iphonesimulator arm64）。
#
# 关键点：
#   * Python-Apple-support 3.12-b15 的 iOS 包是**动态** Python.framework（不是 .a）；App 链接
#     `@rpath/Python.framework/Python`，运行时从 <App.app>/Frameworks/Python.framework/Python 加载。
#   * 可执行文件只写 LC_RPATH = @executable_path/Frameworks；不写绝对 rpath（与真实 App 一致）。
#   * lib-dynload/*.so 不能直接放 App 里 dlopen；由 build_ios_bundle.py 转成 Frameworks/<mod>.framework。
#   * 不加 -g0（swiftc 不接受）；不依赖 xcrun/xcodebuild。
#
# 用法：build_ios.sh [device|simulator|all]
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

MODE="${1:-all}"
EV="${EVIDENCE}/ios"
mkdir -p "${EV}"

build_one() {
  local kind="$1"
  local slice target sdk obj app label
  if [ "${kind}" = "device" ]; then
    slice="${IOS_SLICE}"; target="arm64-apple-ios${IOS_MIN}"; sdk="${IPHONEOS_SDK}"
    obj="${BUILD}/ios/mjpilot_embed.o"; app="${BUILD}/ios/MjpilotGate.app"; label="iphoneos-arm64"
  else
    slice="${SIM_SLICE}"; target="arm64-apple-ios${IOS_MIN}-simulator"; sdk="${IPHONESIM_SDK}"
    obj="${BUILD}/ios-sim/mjpilot_embed.o"; app="${BUILD}/ios-sim/MjpilotGate.app"; label="iphonesimulator-arm64"
  fi
  local log="${EV}/${kind}-build.log"
  : > "${log}"
  echo "=== build ${label}" | tee -a "${log}"
  mkdir -p "$(dirname "${obj}")"

  echo "--- [1/3] bundle resources (Python.framework + stdlib + extension frameworks + app; no executable yet)" | tee -a "${log}"
  "${PYTHON}" "${SPIKE_DIR}/scripts/build_ios_bundle.py" --slice "${kind}" --out "${app}" --minos "${IOS_MIN}" 2>&1 | tee -a "${log}"

  echo "--- [2/3] clang: mjpilot_embed.c -> mjpilot_embed.o" | tee -a "${log}"
  echo "    ${CC} -target ${target} -isysroot ${sdk} ... -c mjpilot_embed.c" >> "${log}"
  "${CC}" -target "${target}" -isysroot "${sdk}" -O2 -g0 -Wall -Wextra -Wno-unused-parameter -fPIC \
    -I "${slice}/Python.framework/Headers" \
    -c "${SPIKE_DIR}/embed/mjpilot_embed.c" -o "${obj}" 2>&1 | tee -a "${log}"

  echo "--- [3/3] swiftc: MjpilotRuntime + GateRunner + AppMain + mjpilot_embed.o -> ${app}/MjpilotGate" | tee -a "${log}"
  echo "    ${SWIFTC} -target ${target} -sdk ${sdk} -F ${slice} -framework Python ... -Xlinker -rpath -Xlinker @executable_path/Frameworks" >> "${log}"
  "${SWIFTC}" -swift-version 5 -O -parse-as-library \
    -target "${target}" -sdk "${sdk}" \
    -import-objc-header "${SPIKE_DIR}/embed/mjpilot_embed.h" \
    "${SPIKE_DIR}/embed/MjpilotRuntime.swift" \
    "${SPIKE_DIR}/host/GateRunner.swift" \
    "${SPIKE_DIR}/ios/AppMain.swift" \
    "${obj}" \
    -F "${slice}" -framework Python -framework UIKit -framework Foundation \
    -Xlinker -rpath -Xlinker @executable_path/Frameworks \
    -o "${app}/MjpilotGate" 2>&1 | tee -a "${log}"

  echo "--- built: ${app}/MjpilotGate ($(stat -f%z "${app}/MjpilotGate") bytes)" | tee -a "${log}"
}

if [ "${MODE}" = "device" ] || [ "${MODE}" = "all" ]; then build_one device; fi
if [ "${MODE}" = "simulator" ] || [ "${MODE}" = "all" ]; then build_one simulator; fi

# ad-hoc 签名（默认开启）：给嵌套 frameworks 与 App 封签，使 `codesign --verify --deep --strict` 通过，
# 便于模拟器尝试与结构完整性检查。**不能**替代真机所需的 Apple Development 证书 + 描述文件；
# 真机/上架必须由 Xcode 用真实 Team 对每个嵌套 framework 与 App 重新签名（Embed & Sign）。
if [ "${MJPILOT_ADHOC_SIGN:-1}" = "1" ]; then
  for kind in device simulator; do
    if [ "${kind}" = "device" ]; then app="${BUILD}/ios/MjpilotGate.app"; else app="${BUILD}/ios-sim/MjpilotGate.app"; fi
    [ -x "${app}/MjpilotGate" ] || continue
    echo "--- ad-hoc sign ${app}"
    for fw in "${app}"/Frameworks/*.framework; do
      /usr/bin/codesign --force --sign - --timestamp=none "${fw}" 2>&1 | tee -a "${EV}/${kind}-build.log"
    done
    /usr/bin/codesign --force --sign - --timestamp=none "${app}" 2>&1 | tee -a "${EV}/${kind}-build.log"
  done
fi
echo "IOS BUILD OK"
