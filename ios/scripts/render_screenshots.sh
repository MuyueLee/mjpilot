#!/bin/bash
# 用真实 bridge fixtures 渲染一组 390×844@2x 截图到 docs/ios/evidence/screenshots/。
# 需要先跑过 ios/scripts/build_host_preview.sh 与 ios/scripts/bootstrap.sh（或至少 stage 资源）。
set -euo pipefail
HANDOFF="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
source "${HANDOFF}/ios/spike/scripts/env.sh"

PREVIEW="${BUILD}/host-preview/MJPilotPreview"
if [ ! -x "${PREVIEW}" ]; then
  bash "${HANDOFF}/ios/scripts/build_host_preview.sh"
fi
if [ ! -d "${HANDOFF}/ios/Build/Resources/app/mjpilot" ]; then
  mkdir -p "${HANDOFF}/ios/Build/Resources/app"
  bash "${HANDOFF}/ios/spike/scripts/stage_app_resources.sh" "${HANDOFF}/ios/Build/Resources/app"
fi
if [ ! -f "${HANDOFF}/ios/Build/Resources/Tiles/tile_back.png" ]; then
  mkdir -p "${HANDOFF}/ios/Build/Resources/Tiles"
  rsync -a "${HANDOFF}/assets/tiles-v1/individual/" "${HANDOFF}/ios/Build/Resources/Tiles/"
fi

export MJPILOT_PREVIEW=1
export MJPILOT_DATA_DIR="${HANDOFF}/ios/Build/host-preview-data/home"
export MJPILOT_PYTHON_HOME="${MACOS_PYHOME}"
export MJPILOT_APP_DIR="${HANDOFF}/ios/Build/Resources/app"
export MJPILOT_TMP_DIR="${HANDOFF}/ios/Build/host-preview-tmp"
export MJPILOT_RESOURCE_ROOT="${HANDOFF}/ios/Build/Resources"
mkdir -p "${MJPILOT_TMP_DIR}"

"${PREVIEW}" render \
  --fixtures "${HANDOFF}/ios/Fixtures" \
  --out "${HANDOFF}/docs/ios/evidence/screenshots" \
  --data-dir "${HANDOFF}/ios/Build/host-preview-data" \
  2>&1 | tee "${HANDOFF}/docs/ios/evidence/screenshots/render.log"
