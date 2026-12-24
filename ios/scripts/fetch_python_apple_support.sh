#!/bin/bash
# 下载并解压 Python-Apple-support 3.12-b15 的 iOS + macOS 支持包到 .toolchain/。
#
# 说明：README-FIRST 建议 CPython 3.12；实测 3.12-b15 只有动态 Python.framework（无静态 .a），
# 因此主工程按官方布局打包动态 framework + stdlib + 12 个扩展框架（见 docs/ios/gate-spike.md）。
# 只下载一次；已有文件会先校验 SHA256，不重复下载。校验失败会退出且不覆盖现有 dist。
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
TOOLCHAIN="${TOOLCHAIN:-${HANDOFF}/.toolchain}"
DL="${TOOLCHAIN}/downloads"
DIST="${TOOLCHAIN}/dist"
mkdir -p "${DL}" "${DIST}"

IOS_TGZ="Python-3.12-iOS-support.b15.tar.gz"
MAC_TGZ="Python-3.12-macOS-support.b15.tar.gz"
IOS_URL="https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/${IOS_TGZ}"
MAC_URL="https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/${MAC_TGZ}"
IOS_SHA="d501a2c298ad6b9f03b7352a98571b0cb3a54945f89cb49a3be00d1b891c36a8"
MAC_SHA="afe4baa0116d8e5c34850754f676c825372eef53641c7a8e2a4a54d8415997b4"

verify() {
  local file="$1" expected="$2" actual
  actual="$(shasum -a 256 "${file}" | awk '{print $1}')"
  if [ "${actual}" != "${expected}" ]; then
    echo "ERROR: SHA256 不匹配 ${file}" >&2
    echo "  expected=${expected}" >&2
    echo "  actual  =${actual}" >&2
    return 1
  fi
}

fetch() {
  local file="$1" url="$2" sha="$3"
  local path="${DL}/${file}"
  if [ -f "${path}" ] && verify "${path}" "${sha}" 2>/dev/null; then
    echo "cached ${file} (sha256 ok)"
    return 0
  fi
  echo "downloading ${file} ..."
  curl -fL --retry 5 --retry-delay 3 --connect-timeout 20 --max-time 600 -o "${path}.part" "${url}"
  verify "${path}.part" "${sha}"
  mv "${path}.part" "${path}"
}

fetch "${IOS_TGZ}" "${IOS_URL}" "${IOS_SHA}"
fetch "${MAC_TGZ}" "${MAC_URL}" "${MAC_SHA}"

mkdir -p "${DIST}/ios" "${DIST}/macos"
if [ ! -d "${DIST}/ios/Python.xcframework" ] || [ ! -f "${DIST}/ios/Python.xcframework/build/utils.sh" ]; then
  rm -rf "${DIST}/ios/Python.xcframework"
  tar -xzf "${DL}/${IOS_TGZ}" -C "${DIST}/ios"
fi
if [ ! -d "${DIST}/macos/Python.xcframework" ]; then
  rm -rf "${DIST}/macos/Python.xcframework"
  tar -xzf "${DL}/${MAC_TGZ}" -C "${DIST}/macos"
fi
[ -x "${DIST}/ios/Python.xcframework/ios-arm64/Python.framework/Python" ] || { echo "ERROR: iOS Python.framework 解压不完整" >&2; exit 1; }
[ -x "${DIST}/macos/Python.xcframework/macos-arm64_x86_64/Python.framework/Python" ] || { echo "ERROR: macOS Python.framework 解压不完整" >&2; exit 1; }
echo "Python-Apple-support 3.12-b15 ready -> ${DIST}"
echo "  iOS:   CPython 3.12.10 dynamic Python.framework + stdlib (device arm64 / simulator arm64+x86_64)"
echo "  macOS: 主机预览/验证用 Python.framework (arm64+x86_64)"
