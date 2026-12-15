#!/usr/bin/env bash
# mjpilot 服务端安装：装文件 + 可选注册 systemd
set -euo pipefail

PREFIX="${PREFIX:-/usr/local}"
DATA="${MJPILOT_DATA:-/var/lib/mjpilot}"
HOST="${MJPILOT_HOST:-0.0.0.0}"
PORT="${MJPILOT_PORT:-9700}"
EXTRA="${MJPILOT_EXTRA:---fill-ai}"
SERVICE="${MJPILOT_SERVICE:-auto}"
SYSTEMCTL="${MJPILOT_SYSTEMCTL:-systemctl}"
UNIT_DIR="${MJPILOT_UNIT_DIR:-/etc/systemd/system}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    sys.exit("需要 Python 3.10+，当前 %s" % sys.version.split()[0])
PY

install -d "$PREFIX/lib" "$PREFIX/bin"
if ! mkdir -p "$DATA" 2>/dev/null || [ ! -w "$DATA" ]; then
  echo "无法写入 $DATA，回退到 $PREFIX/var"
  DATA="$PREFIX/var"
  mkdir -p "$DATA"
fi
rm -rf "$PREFIX/lib/mjpilot"
cp -r "$SRC/mjpilot" "$PREFIX/lib/mjpilot"
find "$PREFIX/lib/mjpilot" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
# 源文件可能是 0600（打包时保留），必须放开读权限，否则服务账号 import 会 Permission denied
chmod -R a+rX "$PREFIX/lib/mjpilot"

# 启动器：写死真实 PREFIX，避免被 MJPILOT_PREFIX 影响
install -m 0755 /dev/stdin "$PREFIX/bin/mjpilot-serve" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$PREFIX/lib\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m mjpilot serve "\$@"
EOF
install -m 0755 "$SRC/bin/mjpilot-ctl" "$PREFIX/bin/mjpilot-ctl" 2>/dev/null || true

echo "已安装：$PREFIX/bin/mjpilot-serve"
echo "数据目录：$DATA"

if [ "$SERVICE" = "0" ]; then
  echo "跳过 systemd（MJPILOT_SERVICE=0）。手动启动："
  echo "  mjpilot-serve --host $HOST --port $PORT $EXTRA"
  exit 0
fi

if ! mkdir -p "$UNIT_DIR" 2>/dev/null || [ ! -w "$UNIT_DIR" ]; then
  echo "无权限写 /etc/systemd/system，跳过服务注册。手动启动："
  echo "  PYTHONPATH=$PREFIX/lib python3 -m mjpilot serve --host $HOST --port $PORT $EXTRA"
  exit 0
fi

# 用户级 systemd（~/.config/systemd/user）不接受 User=/Group= 与沙箱项，
# 且 WantedBy 必须是 default.target；按 UNIT_DIR 位置自动判断。
case "$UNIT_DIR" in
  "$HOME"/*) USER_MODE=1 ;;
  *)         USER_MODE="${MJPILOT_USER_MODE:-0}" ;;
esac

RUNUSER="${MJPILOT_USER:-$(id -un)}"
RUGROUP="$(id -gn "$RUNUSER" 2>/dev/null || echo "$RUNUSER")"
if [ "$(id -u)" = "0" ]; then
  chown -R "$RUNUSER:$RUGROUP" "$DATA" 2>/dev/null || true
  chown -R root:root "$PREFIX/lib" 2>/dev/null || true
  chmod -R a+rX "$PREFIX/lib" 2>/dev/null || true
fi
sed -e "s|@USER@|$RUNUSER|g" -e "s|@GROUP@|$RUGROUP|g" \
    -e "s|@PREFIX@|$PREFIX|g" -e "s|@DATA@|$DATA|g" \
    -e "s|@HOST@|$HOST|g" -e "s|@PORT@|$PORT|g" -e "s|@EXTRA@|$EXTRA|g" \
    "$SRC/systemd/mjpilot.service.in" > "$UNIT_DIR/mjpilot.service"

if [ "$USER_MODE" = "1" ]; then
  # 用户单元：去掉仅系统单元允许的指令，target 换 default.target
  sed -i -e '/^User=/d' -e '/^Group=/d' \
         -e '/^ProtectSystem=/d' -e '/^NoNewPrivileges=/d' \
         -e '/^PrivateTmp=/d' -e '/^ReadWritePaths=/d' \
         -e 's/^WantedBy=.*/WantedBy=default.target/' \
         "$UNIT_DIR/mjpilot.service"
fi

$SYSTEMCTL daemon-reload
$SYSTEMCTL enable --now mjpilot
sleep 1
$SYSTEMCTL --no-pager --lines=0 status mjpilot || true
echo "服务已注册：$SYSTEMCTL status mjpilot"
