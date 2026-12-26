#!/bin/bash
# Xcode 构建后阶段：把 CPython stdlib、12 个扩展框架、mjpilot 核心（原样拷贝）、53 条向量与牌面素材
# 安装进已签名的 App bundle。由 Xcode 在 "Embed Frameworks" 之后调用（需要 Xcode 注入的环境变量）。
#
# 资源布局与 ios/scripts/build_ios_app.sh、ios/spike/scripts/build_ios_bundle.py 完全一致：
#   <App.app>/python/lib/python3.12            stdlib（裁剪非运行时目录）
#   <App.app>/python/lib/python3.12/lib-dynload/<mod>.cpython-312-<platform>.fwork
#   <App.app>/Frameworks/<mod>.framework/<mod> 12 个扩展模块（逐个签名）
#   <App.app>/app/mjpilot + vectors + mjpilot_embed_runtime.py
#   <App.app>/Tiles/*.png
# Python.framework 由 Xcode 的 Embed Frameworks 阶段负责嵌入与签名。
set -euo pipefail

APP="${CODESIGNING_FOLDER_PATH:?xcode_process_python.sh 必须由 Xcode 构建阶段调用}"
ROOT="${SRCROOT:?missing SRCROOT}"
HANDOFF="$(cd "${ROOT}/.." && pwd)"
XCFW="${ROOT}/Build/Python.xcframework"
[ -d "${XCFW}" ] || { echo "ERROR: 缺少 ${XCFW}；先运行 ios/scripts/bootstrap.sh" >&2; exit 1; }

if [ "${EFFECTIVE_PLATFORM_NAME:-}" = "-iphonesimulator" ]; then
  SLICE="${XCFW}/ios-arm64_x86_64-simulator"
  PLATFORM="iphonesimulator"
else
  SLICE="${XCFW}/ios-arm64"
  PLATFORM="iphoneos"
fi
# Python-Apple-support 把一个 slice 的 stdlib 分成两份：
#   <XCFramework>/lib/python3.12                 公共 .py 标准库（encodings/json/...）
#   <slice>/lib-arm64/python3.12                _sysconfigdata + lib-dynload/*.so
# 两者都必须安装到 <App.app>/python/lib/python3.12，否则 Py_Initialize 在 init_fs_encoding
# 找不到 encodings/codecs 而失败（首次模拟器启动实测踩坑）。
STDLIB_COMMON="${XCFW}/lib/python3.12"
STDLIB_SLICE="${SLICE}/lib-arm64/python3.12"
STDLIB_DST="${APP}/python/lib/python3.12"
FW_ROOT="${APP}/Frameworks"
MODULES="_bisect _bz2 _datetime _json _lzma _opcode _random _sha2 _socket _sqlite3 _ssl _uuid math zlib"
IDENTITY="${EXPANDED_CODE_SIGN_IDENTITY:--}"
[ -n "${IDENTITY}" ] || IDENTITY="-"

echo "[mjpilot] install stdlib -> ${STDLIB_DST}"
rm -rf "${APP}/python"
mkdir -p "${STDLIB_DST}/lib-dynload"
rsync -a \
  --exclude '__pycache__' --exclude '*.pyc' --exclude '*.so' \
  --exclude 'lib-dynload' --exclude 'site-packages' \
  --exclude 'test' --exclude 'idlelib' --exclude 'tkinter' --exclude 'turtledemo' \
  --exclude 'ensurepip' --exclude 'venv' --exclude 'lib2to3' --exclude 'pydoc_data' \
  --exclude 'curses' --exclude 'dbm' --exclude 'unittest' --exclude 'multiprocessing' \
  --exclude 'ctypes' --exclude 'wsgiref' --exclude 'xml' --exclude 'xmlrpc' \
  "${STDLIB_COMMON}/" "${STDLIB_DST}/"
cp "${STDLIB_SLICE}"/_sysconfigdata*.py "${STDLIB_DST}/" 2>/dev/null || true

echo "[mjpilot] install ${PLATFORM} extension frameworks"
mkdir -p "${FW_ROOT}"
for mod in ${MODULES}; do
  src="${STDLIB_SLICE}/lib-dynload/${mod}.cpython-312-${PLATFORM}.so"
  if [ ! -f "${src}" ]; then
    echo "ERROR: 缺少扩展模块 ${src}" >&2
    exit 1
  fi
  fw="${FW_ROOT}/${mod}.framework"
  rm -rf "${fw}"
  mkdir -p "${fw}"
  cp "${src}" "${fw}/${mod}"
  chmod 755 "${fw}/${mod}"
  cp "${XCFW}/build/iOS-dylib-Info-template.plist" "${fw}/Info.plist"
  clean="$(printf '%s' "${mod}" | sed 's/^_*//; s/_/-/g')"
  /usr/libexec/PlistBuddy \
    -c "Set :CFBundleExecutable ${mod}" \
    -c "Set :CFBundleIdentifier com.mjpilot.ios.ext.${clean}" \
    "${fw}/Info.plist" >/dev/null
  printf 'Frameworks/%s.framework/%s\n' "${mod}" "${mod}" > "${STDLIB_DST}/lib-dynload/${mod}.cpython-312-${PLATFORM}.fwork"
  printf 'python/lib/python3.12/lib-dynload/%s.cpython-312-%s.fwork\n' "${mod}" "${PLATFORM}" > "${fw}/${mod}.origin"
  /usr/bin/codesign --force --sign "${IDENTITY}" --timestamp=none "${fw}" >/dev/null
done

echo "[mjpilot] install app code (mjpilot core byte-identical) + vectors + embed shim"
rm -rf "${APP}/app"
mkdir -p "${APP}/app/mjpilot/vectors"
rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude 'tests' "${HANDOFF}/mjpilot/" "${APP}/app/mjpilot/"
rsync -a --exclude '__pycache__' "${HANDOFF}/tests/vectors/" "${APP}/app/mjpilot/vectors/"
cp "${ROOT}/MJPilot/Native/mjpilot_embed_runtime.py" "${APP}/app/mjpilot_embed_runtime.py"

echo "[mjpilot] install tiles"
rm -rf "${APP}/Tiles"
mkdir -p "${APP}/Tiles"
cp "${HANDOFF}/assets/tiles-v1/individual/"*.png "${APP}/Tiles/"
echo "[mjpilot] embedded Python runtime ready ($(du -sh "${APP}" | awk '{print $1}'))"
