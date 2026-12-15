#!/usr/bin/env bash
# mjpilot 一键安装：本机 CLI + 可选服务端
set -euo pipefail

PREFIX="${PREFIX:-$HOME/.local}"
MODE="${1:-cli}"

need_python() {
  command -v python3 >/dev/null || { echo "需要 python3 3.11+"; exit 1; }
  python3 - <<'PY'
import sys
if sys.version_info < (3, 11):
    sys.exit("需要 Python 3.11+，当前 %s" % sys.version.split()[0])
PY
}

install_cli() {
  need_python
  local src
  src="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
  mkdir -p "$PREFIX/lib" "$PREFIX/bin"
  rm -rf "$PREFIX/lib/mjpilot"
  cp -r "$src/mjpilot" "$PREFIX/lib/mjpilot"
  cat > "$PREFIX/bin/mjpilot" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$PREFIX/lib\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m mjpilot "\$@"
EOF
  chmod +x "$PREFIX/bin/mjpilot"
  echo "已安装到 $PREFIX/bin/mjpilot"
  case ":$PATH:" in
    *":$PREFIX/bin:"*) ;;
    *) echo "提示：把 $PREFIX/bin 加进 PATH" ;;
  esac
}

install_server() {
  install_cli
  local unit=/etc/systemd/system/mjpilot.service
  if [ -w /etc/systemd/system ]; then
    cat > "$unit" <<EOF
[Unit]
Description=mjpilot 四川麻将服务端
After=network.target

[Service]
Type=simple
WorkingDirectory=$PREFIX/lib
Environment=MJPILOT_DB=/var/lib/mjpilot/mjpilot.db
ExecStart=/usr/bin/python3 -m mjpilot serve --host 0.0.0.0 --port 9700
Restart=always

[Install]
WantedBy=multi-user.target
EOF
    mkdir -p /var/lib/mjpilot
    systemctl daemon-reload && systemctl enable --now mjpilot
    echo "服务已启动：systemctl status mjpilot"
  else
    echo "无权限写 systemd，跳过服务注册；可直接运行："
    echo "  python3 -m mjpilot serve --host 0.0.0.0 --port 9700"
  fi
}

case "$MODE" in
  cli) install_cli ;;
  server) install_server ;;
  *) echo "用法: $0 [cli|server]"; exit 2 ;;
esac
