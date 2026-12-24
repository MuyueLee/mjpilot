#!/bin/bash
# 主机端到端验证（真实 CPython 3.12.10 + mjpilot.bridge + AppModel + 自动存档/跨进程恢复）：
#   A. seed=95 passive：定缺→出牌→窗口 8 秒超时自动 pass→自摸胡→ai_only 逐张推进→结算→下一局→后台存档
#   B. 新进程从受信存档恢复，逐字段比对并继续出牌
#   C. seed=11 + exchange_three + 自杠：换三张→定缺→补杠→结算（覆盖 exchange / kong_add / 结算账本）
# 结果写入 docs/ios/evidence/host-flow/ 与 docs/ios/evidence/host-flow-exchange/。
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "${HANDOFF}/ios/spike/scripts/env.sh"

PREVIEW="${BUILD}/host-preview/MJPilotPreview"
if [ ! -x "${PREVIEW}" ]; then
  bash "${HANDOFF}/ios/scripts/build_host_preview.sh"
fi
if [ ! -d "${HANDOFF}/ios/Build/Resources/app/mjpilot" ]; then
  bash "${HANDOFF}/ios/scripts/bootstrap.sh"
fi

EV="${HANDOFF}/docs/ios/evidence"
rm -rf "${HANDOFF}/ios/Build/host-flow" "${HANDOFF}/ios/Build/host-flow-exchange" "${EV}/host-flow" "${EV}/host-flow-exchange"
mkdir -p "${HANDOFF}/ios/Build/host-preview-tmp" "${EV}/host-flow" "${EV}/host-flow-exchange"

run_flow() {
  local seed="$1" extra="$2" data_dir="$3" out_dir="$4"
  export MJPILOT_PREVIEW=1
  export MJPILOT_DATA_DIR="${data_dir}"
  export MJPILOT_PYTHON_HOME="${MACOS_PYHOME}"
  export MJPILOT_APP_DIR="${HANDOFF}/ios/Build/Resources/app"
  export MJPILOT_TMP_DIR="${HANDOFF}/ios/Build/host-preview-tmp"
  export MJPILOT_RESOURCE_ROOT="${HANDOFF}/ios/Build/Resources"
  # shellcheck disable=SC2086
  "${PREVIEW}" flow --seed "${seed}" ${extra} --data-dir "${data_dir}" --out "${out_dir}/flow-result.json" \
    2>&1 | tee "${out_dir}/flow.log"
}

echo "=== A. full game: seed=95 (miss, window timeout, selfdraw, ai_only, settle, next round) ==="
run_flow 95 "" "${HANDOFF}/ios/Build/host-flow/data" "${EV}/host-flow"

echo "=== B. new process restore from trusted archive + continue ==="
export MJPILOT_PREVIEW=1
export MJPILOT_PYTHON_HOME="${MACOS_PYHOME}"
export MJPILOT_APP_DIR="${HANDOFF}/ios/Build/Resources/app"
export MJPILOT_TMP_DIR="${HANDOFF}/ios/Build/host-preview-tmp"
export MJPILOT_RESOURCE_ROOT="${HANDOFF}/ios/Build/Resources"
export MJPILOT_DATA_DIR="${HANDOFF}/ios/Build/host-flow/data"
"${PREVIEW}" restore \
  --data-dir "${HANDOFF}/ios/Build/host-flow/data" \
  --saved "${EV}/host-flow/saved-state.json" \
  --out "${EV}/host-flow/restore-result.json" \
  2>&1 | tee "${EV}/host-flow/restore.log"

echo "=== C. exchange-three + self kong: seed=11 ==="
run_flow 11 "--exchange 1 --selfkong 1" "${HANDOFF}/ios/Build/host-flow-exchange/data" "${EV}/host-flow-exchange"

echo "=== D. hit testing: design coords -> TableHitLayout targets ==="
export MJPILOT_PREVIEW=1
export MJPILOT_DATA_DIR="${HANDOFF}/ios/Build/host-flow/data"
export MJPILOT_PYTHON_HOME="${MACOS_PYHOME}"
export MJPILOT_APP_DIR="${HANDOFF}/ios/Build/Resources/app"
export MJPILOT_TMP_DIR="${HANDOFF}/ios/Build/host-preview-tmp"
export MJPILOT_RESOURCE_ROOT="${HANDOFF}/ios/Build/Resources"
"${PREVIEW}" hit --fixtures "${HANDOFF}/ios/Fixtures" --out "${EV}/host-flow/hit-result.json" \
  2>&1 | tee "${EV}/host-flow/hit.log"

echo "HOST VERIFY OK"
