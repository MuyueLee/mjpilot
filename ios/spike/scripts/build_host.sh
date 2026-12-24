#!/bin/bash
# 构建并运行 macOS 主机 Gate 探针（Swift → C 嵌入层 → CPython 3.12 → mjpilot）。
# 产物：.toolchain/build/host/{MjpilotHost, mjpilot_embed.o, resources/app}
# 证据：ios/spike/evidence/host/（host-gate.log、host-restore.log、gate-result.json、restore-result.json、state-*.json）
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

OUT="${BUILD}/host"
RES="${OUT}/resources"
RUN="${OUT}/run"
EV="${EVIDENCE}/host"
mkdir -p "${OUT}" "${EV}"
rm -rf "${RUN}" "${EV}"; mkdir -p "${RUN}" "${EV}"

echo "== [1/5] stage app resources (mjpilot + vectors + embed runtime)"
"${SPIKE_DIR}/scripts/stage_app_resources.sh" "${RES}/app"

echo "== [2/6] clang: 纯 C 探针 probe_c.c -> probe_c（先于 Swift 桥，直接 Py_InitializeFromConfig + 调 mjpilot）"
"${CC}" -isysroot "${MACOS_SDK}" -mmacosx-version-min=13.0 -O1 -g0 -Wall -Wextra \
  -Wno-unused-parameter \
  -I "${MACOS_PYHOME}/include/python3.12" -F "${MACOS_SLICE}" -framework Python \
  -Wl,-rpath,"${MACOS_SLICE}" \
  -o "${OUT}/probe_c" "${SPIKE_DIR}/probe/probe_c.c"
mkdir -p "${RUN}/probe-data" "${RUN}/probe-tmp"
set +e
"${OUT}/probe_c" "${MACOS_PYHOME}" "${HANDOFF_ROOT}" "${HANDOFF_ROOT}/tests/vectors" \
  "${RUN}/probe-data" "${RUN}/probe-tmp" > "${EV}/host-probe-c.log" 2> "${EV}/host-probe-c.err"
PRC=$?
set -e
echo "   probe_c exit=${PRC}"
grep -E '^(mjpilot.version|selftest|bridge.save_session.len|bridge.load_session.state_matches_before|probe_c.result)=' "${EV}/host-probe-c.log" || true
if [ "${PRC}" -ne 0 ]; then echo "PROBE_C FAILED"; cat "${EV}/host-probe-c.err" >&2; exit 1; fi

echo "== [3/6] clang: mjpilot_embed.c -> mjpilot_embed.o (macOS arm64, macOS SDK)"
"${CC}" -isysroot "${MACOS_SDK}" -mmacosx-version-min=13.0 -O2 -g0 -Wall -Wextra \
  -Wno-unused-parameter -fPIC \
  -I "${MACOS_PYHOME}/include/python3.12" \
  -c "${SPIKE_DIR}/embed/mjpilot_embed.c" -o "${OUT}/mjpilot_embed.o"

echo "== [4/6] swiftc: MjpilotRuntime + GateRunner + MjpilotHost + mjpilot_embed.o -> MjpilotHost"
"${SWIFTC}" -swift-version 5 -O -parse-as-library \
  -target arm64-apple-macosx13.0 -sdk "${MACOS_SDK}" \
  -import-objc-header "${SPIKE_DIR}/embed/mjpilot_embed.h" \
  "${SPIKE_DIR}/embed/MjpilotRuntime.swift" \
  "${SPIKE_DIR}/host/GateRunner.swift" \
  "${SPIKE_DIR}/host/MjpilotHost.swift" \
  "${OUT}/mjpilot_embed.o" \
  -F "${MACOS_SLICE}" -framework Python \
  -Xlinker -rpath -Xlinker "${MACOS_SLICE}" \
  -o "${OUT}/MjpilotHost"

echo "== [5/6] run gate (fresh interpreter)"
set +e
"${OUT}/MjpilotHost" gate --home "${MACOS_PYHOME}" --resources "${RES}" \
  --run-dir "${RUN}" --artifacts "${EV}" > "${EV}/host-gate.log" 2> "${EV}/host-gate.err"
RC1=$?
echo "   gate exit=${RC1} log=${EV}/host-gate.log"
grep -E 'HOST_GATE=' "${EV}/host-gate.log" || true

echo "== [6/6] run restore (fresh process + fresh interpreter, from trusted-save.json)"
"${OUT}/MjpilotHost" restore --home "${MACOS_PYHOME}" --resources "${RES}" \
  --run-dir "${RUN}" --artifacts "${EV}" > "${EV}/host-restore.log" 2> "${EV}/host-restore.err"
RC2=$?
echo "   restore exit=${RC2} log=${EV}/host-restore.log"
grep -E 'HOST_RESTORE=' "${EV}/host-restore.log" || true
set -e
if [ "${RC1}" -ne 0 ] || [ "${RC2}" -ne 0 ]; then
  echo "HOST GATE FAILED"; cat "${EV}/host-gate.err" "${EV}/host-restore.err" >&2; exit 1
fi

# 运行产物指纹（不把含隐藏手牌的 trusted-save.json 复制进 evidence）
shasum -a 256 "${RUN}/trusted-save.json" | awk '{print $1}' > "${EV}/trusted-save.sha256"
{
  echo "host: $(uname -m) $(sw_vers -productVersion)"
  echo "xcode: $(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' /Applications/Xcode.app/Contents/Info.plist 2>/dev/null || echo unknown)"
  echo "swiftc: $("${SWIFTC}" --version 2>/dev/null | head -1)"
  echo "clang: $("${CC}" --version 2>/dev/null | head -1)"
  echo "trusted-save.sha256: $(cat "${EV}/trusted-save.sha256")"
  echo "--- probe_c (pure C, same macOS framework; see host-probe-c.log):"
  grep -E '^(probe_c.result|selftest|mjpilot.version|bridge.save_session.len|bridge.load_session.state_matches_before)=' "${EV}/host-probe-c.log" 2>/dev/null || true
} > "${EV}/environment.txt"
echo "HOST OK: evidence -> ${EV}"
