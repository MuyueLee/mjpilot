#!/usr/bin/env bash
# 构建 APK：
#   ./build.sh             # debug
#   ./build.sh release     # release（使用 debug 签名，可直接安装）
# 工具链默认在 ../.toolchain（JDK17 / Android SDK 34 / Gradle 8.9）。
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
TC="${MJPILOT_ANDROID_TOOLCHAIN:-$ROOT/.toolchain}"
export JAVA_HOME="${JAVA_HOME:-$TC/jdk}"
export ANDROID_HOME="${ANDROID_HOME:-$TC/sdk}"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export ANDROID_USER_HOME="${ANDROID_USER_HOME:-$TC/android-home}"
export GRADLE_USER_HOME="${GRADLE_USER_HOME:-$TC/gradle-home}"
export PATH="$JAVA_HOME/bin:$PATH"
GRADLE="${GRADLE_BIN:-$TC/gradle/gradle-8.9/bin/gradle}"

"$HERE/sync_python.sh"

TASK=assembleDebug
OUT=app/build/outputs/apk/debug/app-debug.apk
if [ "${1:-debug}" = "release" ]; then
  TASK=assembleRelease
  OUT=app/build/outputs/apk/release/app-release.apk
fi

# 直连下载更快；若你的网络需要代理，删掉 env -u 前缀即可
env -u http_proxy -u https_proxy -u HTTP_PROXY -u HTTPS_PROXY \
  "$GRADLE" --no-daemon -p "$HERE" "$TASK"

mkdir -p "$HERE/dist"
VER="$(python3 -c "import re;print(re.search(r'versionName \"(.+?)\"',open('$HERE/app/build.gradle').read()).group(1))")"
cp "$HERE/$OUT" "$HERE/dist/mjpilot-android-$VER-$([ "${1:-debug}" = release ] && echo release || echo debug).apk"
ls -lh "$HERE/dist"
