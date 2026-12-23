#!/usr/bin/env bash
# mjpilot 客户端安装：装到 PREFIX（默认 ~/.local）
set -euo pipefail

PREFIX="${PREFIX:-$HOME/.local}"
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    sys.exit("需要 Python 3.10+，当前 %s" % sys.version.split()[0])
PY

install -d "$PREFIX/lib" "$PREFIX/bin"
rm -rf "$PREFIX/lib/mjpilot"
cp -r "$SRC/mjpilot" "$PREFIX/lib/mjpilot"
find "$PREFIX/lib/mjpilot" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
chmod -R a+rX "$PREFIX/lib/mjpilot" 2>/dev/null || true

install -m 0755 /dev/stdin "$PREFIX/bin/mjpilot" <<EOF
#!/usr/bin/env bash
export PYTHONPATH="$PREFIX/lib\${PYTHONPATH:+:\$PYTHONPATH}"
# 默认记录日志；serve 交给 systemd/journald，不写本地文件
first=""
for a in "\$@"; do case "\$a" in -*) ;; *) first="\$a"; break ;; esac; done
if [ "\$first" = "serve" ]; then
  exec python3 -m mjpilot "\$@"
fi
exec python3 -m mjpilot --auto-log "" "\$@"
EOF

echo "已安装：$PREFIX/bin/mjpilot"
case ":$PATH:" in
  *":$PREFIX/bin:"*) ;;
  *) echo "提示：把 $PREFIX/bin 加进 PATH，例如"
     echo "  echo 'export PATH=\"$PREFIX/bin:\$PATH\"' >> ~/.bashrc" ;;
esac
"$PREFIX/bin/mjpilot" --help >/dev/null && echo "自检通过"
