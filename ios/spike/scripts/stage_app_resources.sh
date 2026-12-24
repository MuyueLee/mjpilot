#!/bin/bash
# 把应用层 Python 资源复制到 <dest>/：
#   <dest>/mjpilot/                 交接包 mjpilot 包（纯 Python；排除 tests 与 __pycache__）
#   <dest>/mjpilot/vectors/         tests/vectors 的 53 条向量（包内默认路径；contract.default_vectors_dir 优先读这里）
#   <dest>/mjpilot_embed_runtime.py C 嵌入层的分发 shim
# 主机与 iOS 用同一份；iOS 上 <dest> = <App.app>/app，主机上 = build/host/resources/app。
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

DEST="${1:?usage: stage_app_resources.sh <dest_app_code_dir>}"
rm -rf "${DEST}"
mkdir -p "${DEST}/mjpilot/vectors"

# 不复制 mjpilot/tests（unittest 套件不需要进 App）与 __pycache__；不改动任何 mjpilot 源文件。
rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude 'tests' \
  "${HANDOFF_ROOT}/mjpilot/" "${DEST}/mjpilot/"
# 53 条契约向量（schema.json + README 一并带上，selftest 会自动跳过 schema.json）。
rsync -a --exclude '__pycache__' "${HANDOFF_ROOT}/tests/vectors/" "${DEST}/mjpilot/vectors/"
cp "${SPIKE_DIR}/embed/mjpilot_embed_runtime.py" "${DEST}/mjpilot_embed_runtime.py"

echo "staged app code -> ${DEST}"
du -sh "${DEST}" "${DEST}/mjpilot"
