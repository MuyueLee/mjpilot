#!/bin/bash
# 公共环境变量：供 ios/spike/scripts/*.sh source。
# 不依赖 xcodebuild / xcrun / simctl：全部直接调用 Xcode toolchain 内的 clang、swiftc、otool、nm 等。
# 这些工具与 SDK 在未接受 Xcode 许可的机器上可直接运行（/usr/bin/otool 等 xcrun shim 会报 license 69）。

export SPIKE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export HANDOFF_ROOT="$(cd "${SPIKE_DIR}/../.." && pwd)"
export TOOLCHAIN="${TOOLCHAIN:-${HANDOFF_ROOT}/.toolchain}"
export BUILD="${BUILD:-${TOOLCHAIN}/build}"
export EVIDENCE="${EVIDENCE:-${SPIKE_DIR}/evidence}"
# Xcode 解析顺序：XCODE 环境变量 → xcode-select 选中的完整 Xcode → 默认安装路径。
# 不写死 SDK 小版本：GitHub Actions 的 xcode-27 runner 与本地 Xcode 27.x 的 SDK 小版本可能不同。
if [ -n "${XCODE:-}" ]; then
  export XCODE
  export DEVELOPER="${XCODE}/Contents/Developer"
else
  _mjpilot_dev="$(xcode-select -p 2>/dev/null || true)"
  case "${_mjpilot_dev}" in
    */Contents/Developer)
      export DEVELOPER="${_mjpilot_dev}"
      export XCODE="${_mjpilot_dev%/Contents/Developer}"
      ;;
    *)
      export XCODE="/Applications/Xcode.app"
      export DEVELOPER="${XCODE}/Contents/Developer"
      ;;
  esac
  unset _mjpilot_dev
fi
if [ ! -x "${DEVELOPER}/Toolchains/XcodeDefault.xctoolchain/usr/bin/swiftc" ]; then
  echo "ERROR: 找不到完整的 Xcode toolchain（DEVELOPER=${DEVELOPER}）。装 Xcode 或设 XCODE=/Applications/Xcode_NN.app" >&2
  exit 1
fi
export TC="${DEVELOPER}/Toolchains/XcodeDefault.xctoolchain/usr/bin"
export CC="${TC}/clang"
export SWIFTC="${TC}/swiftc"
export OTOOL="${TC}/otool"
export NM="${TC}/nm"
export LIPO="${TC}/lipo"
export FILE="/usr/bin/file"
# Python 3.10+：优先用工作区的测试 venv（含 PyYAML），否则回退系统 python3。
# 允许调用方通过 PYTHON=... 覆盖；不在脚本里硬编码个人路径为唯一选项。
if [ -z "${PYTHON:-}" ]; then
  for cand in "${HANDOFF_ROOT}/../../.venv-mjpilot/bin/python" "${HANDOFF_ROOT}/../.venv-mjpilot/bin/python" "${HANDOFF_ROOT}/.venv/bin/python" "$(command -v python3 2>/dev/null || true)"; do
    if [ -n "${cand}" ] && [ -x "${cand}" ] && "${cand}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      PYTHON="${cand}"
      break
    fi
  done
fi
export PYTHON="${PYTHON:?需要 Python 3.10+（可用 PYTHON=/path/to/python3 覆盖）}"

# SDK 选型：显式环境变量 → 该 Xcode 自带的最新 SDK（按版本号排序取最大）。
# 本地实测基准为 Xcode 27.3 / iPhoneOS 27.3，但 CI runner 的 SDK 小版本跟随其镜像，不保证一致。
_mjpilot_pick_sdk() {
  ls -d "${DEVELOPER}/Platforms/$1.platform/Developer/SDKs/$1"*.sdk 2>/dev/null | sort -V | tail -1
}
export MACOS_SDK="${MACOS_SDK:-$(_mjpilot_pick_sdk MacOSX)}"
export IPHONEOS_SDK="${IPHONEOS_SDK:-$(_mjpilot_pick_sdk iPhoneOS)}"
export IPHONESIM_SDK="${IPHONESIM_SDK:-$(_mjpilot_pick_sdk iPhoneSimulator)}"
unset -f _mjpilot_pick_sdk
for _mjpilot_sdk in "${MACOS_SDK}" "${IPHONEOS_SDK}" "${IPHONESIM_SDK}"; do
  if [ -z "${_mjpilot_sdk}" ] || [ ! -d "${_mjpilot_sdk}" ]; then
    echo "ERROR: 缺少 iOS/macOS SDK（MACOS_SDK=${MACOS_SDK} IPHONEOS_SDK=${IPHONEOS_SDK} IPHONESIM_SDK=${IPHONESIM_SDK}）" >&2
    exit 1
  fi
done
unset _mjpilot_sdk
export IOS_MIN="${IOS_MIN:-13.0}"

# Python-Apple-support 3.12-b15 解压位置（见 .toolchain/downloads/SHA256SUMS.download.txt）
export IOS_XCFW="${IOS_XCFW:-${TOOLCHAIN}/dist/ios/Python.xcframework}"
export MACOS_XCFW="${MACOS_XCFW:-${TOOLCHAIN}/dist/macos/Python.xcframework}"
export MACOS_SLICE="${MACOS_SLICE:-${MACOS_XCFW}/macos-arm64_x86_64}"
export MACOS_PYHOME="${MACOS_PYHOME:-${MACOS_SLICE}/Python.framework/Versions/3.12}"
export IOS_SLICE="${IOS_SLICE:-${IOS_XCFW}/ios-arm64}"
export SIM_SLICE="${SIM_SLICE:-${IOS_XCFW}/ios-arm64_x86_64-simulator}"

mkdir -p "${BUILD}" "${EVIDENCE}"
