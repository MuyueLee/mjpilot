#!/usr/bin/env bash
# 把发布存档部署到远端主机（客户端用户级 + 服务端 systemd）
#
#   bash tools/deploy-remote.sh 0.2.3 lixiaobai@192.168.110.129 [端口] [sudo密码环境变量名]
#
# 需要：SSH 密钥免密登录；远端有 python3.10+；服务端安装要 sudo。
# 密码从环境变量读取（默认 MJPILOT_SUDO_PW），不落盘、不进命令历史。
set -euo pipefail

VER="${1:?用法: deploy-remote.sh <版本号> <user@host> [端口]}"
TARGET="${2:?缺少 user@host}"
PORT="${3:-19872}"
PW="${MJPILOT_SUDO_PW:-}"
KEY="${MJPILOT_SSH_KEY:-$HOME/.ssh/id_ed25519}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REL="$ROOT/releases/v$VER"
CLI_PKG="$REL/mjpilot-client-$VER.tar.gz"
SRV_PKG="$REL/mjpilot-server-$VER.tar.gz"
SRC_PKG="$REL/mjpilot-$VER-src.tar.gz"

for f in "$CLI_PKG" "$SRV_PKG" "$SRC_PKG" "$REL/SHA256SUMS"; do
  [ -f "$f" ] || { echo "缺少 $f（先 python3 tools/release.py）"; exit 1; }
done

SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o ConnectTimeout=10 "$TARGET")
SCP=(scp -i "$KEY" -o StrictHostKeyChecking=no)

echo "== 1/6 传输 v$VER 到 $TARGET =="
"${SCP[@]}" "$CLI_PKG" "$SRV_PKG" "$SRC_PKG" "$REL/SHA256SUMS" "$TARGET:/tmp/" >/dev/null

echo "== 2/6 校验传输完整性 =="
"${SSH[@]}" 'cd /tmp && sha256sum -c SHA256SUMS 2>&1 | grep -v "win.zip" | tail -4'

echo "== 3/6 停服务并清理旧安装 =="
"${SSH[@]}" "PW='$PW'; printf '%s\n' \"\$PW\" | sudo -S -p '' systemctl stop mjpilot 2>/dev/null || true
rm -rf \"\$HOME/.local/lib/mjpilot\" \"\$HOME/.local/bin/mjpilot\"
printf '%s\n' \"\$PW\" | sudo -S -p '' rm -rf /opt/mjpilot"

echo "== 4/6 解包并安装 =="
"${SSH[@]}" "set -e
PW='$PW'
rm -rf /tmp/dep && mkdir -p /tmp/dep/c /tmp/dep/s
tar xzf /tmp/mjpilot-client-$VER.tar.gz -C /tmp/dep/c --strip-components=1
tar xzf /tmp/mjpilot-server-$VER.tar.gz -C /tmp/dep/s --strip-components=1
PREFIX=\"\$HOME/.local\" bash /tmp/dep/c/install.sh 2>&1 | tail -2
printf '%s\n' \"\$PW\" | sudo -S -p '' env PREFIX=/opt/mjpilot MJPILOT_DATA=/var/lib/mjpilot \\
  MJPILOT_SERVICE=1 MJPILOT_USER=\$(id -un) MJPILOT_PORT=$PORT bash /tmp/dep/s/install.sh 2>&1 | tail -3"

echo "== 5/6 校验版本与能力 =="
"${SSH[@]}" "set -e
python3 -c \"import sys;sys.path.insert(0,'\$HOME/.local/lib');import mjpilot;print('  client',mjpilot.__version__)\"
PYTHONPATH=/opt/mjpilot/lib python3 -c \"import mjpilot;print('  server',mjpilot.__version__)\"
systemctl is-active mjpilot; ss -ltn | grep -c $PORT"

echo "== 6/6 用发布源码快照跑一遍测试 =="
"${SSH[@]}" "set -e
rm -rf /tmp/dep/src && mkdir -p /tmp/dep/src
tar xzf /tmp/mjpilot-$VER-src.tar.gz -C /tmp/dep/src
cd /tmp/dep/src && python3 -m mjpilot.tests.run_all 2>&1 | tail -3"

echo
echo "部署完成：$TARGET 已运行 v$VER（端口 $PORT）"
