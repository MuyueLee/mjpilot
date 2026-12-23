#!/usr/bin/env bash
# 打两个独立安装包：服务端 mjpilot-server-<ver>.tar.gz、客户端 mjpilot-client-<ver>.tar.gz
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VER="$(python3 -c "import sys;sys.path.insert(0,'$ROOT');import mjpilot;print(mjpilot.__version__)")"
OUT="$ROOT/dist"
mkdir -p "$OUT"        # 全新检出时 dist/ 可能不存在
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

SERVER_MODULES=(
  "mjpilot/__init__.py" "mjpilot/__main__.py" "mjpilot/rules.yaml"
  "mjpilot/core" "mjpilot/net" "mjpilot/agents" "mjpilot/platform"
  "mjpilot/cli/__init__.py" "mjpilot/cli/app.py" \
  "mjpilot/cli/tty.py" "mjpilot/cli/color.py" \
  "mjpilot/contract.py" "mjpilot/replay_report.py"
)
CLIENT_MODULES=(
  "mjpilot/__init__.py" "mjpilot/__main__.py" "mjpilot/rules.yaml"
  "mjpilot/core" "mjpilot/net" "mjpilot/agents" "mjpilot/cli" "mjpilot/store" "mjpilot/platform" "mjpilot/bridge"
  "mjpilot/contract.py" "mjpilot/replay_report.py"
)

copy_tree() {
  local dest="$1"; shift
  for item in "$@"; do
    mkdir -p "$dest/$(dirname "$item")"
    cp -r "$ROOT/$item" "$dest/$item"
  done
  find "$dest" -name '__pycache__' -type d -prune -exec rm -rf {} +
  find "$dest" -name '*.pyc' -delete
}

write_launcher() {
  local path="$1" name="$2" cmd="$3"
  if [ -n "$cmd" ]; then
    cat > "$path" <<EOF
#!/usr/bin/env bash
PREFIX="\${MJPILOT_PREFIX:-\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)}"
export PYTHONPATH="\$PREFIX/lib\${PYTHONPATH:+:\$PYTHONPATH}"
# 专用启动器：服务入口，日志交 systemd/journald，不附带 auto-log 参数。
exec python3 -m mjpilot $cmd "\$@"
EOF
  else
    cat > "$path" <<EOF
#!/usr/bin/env bash
PREFIX="\${MJPILOT_PREFIX:-\$(cd "\$(dirname "\${BASH_SOURCE[0]}")/.." && pwd)}"
export PYTHONPATH="\$PREFIX/lib\${PYTHONPATH:+:\$PYTHONPATH}"
# 默认记录日志；serve 交给 systemd/journald，不写本地文件
first=""
for a in "\$@"; do case "\$a" in -*) ;; *) first="\$a"; break ;; esac; done
if [ "\$first" = "serve" ]; then
  exec python3 -m mjpilot serve "\$@"
fi
exec python3 -m mjpilot --auto-log= "\$@"
EOF
  fi
  chmod +x "$path"
}
# ---------------- server ----------------
S="$WORK/server/mjpilot-server-$VER"
mkdir -p "$S"
copy_tree "$S" "${SERVER_MODULES[@]}"
cp -r "$ROOT/tests/vectors" "$S/mjpilot/vectors"
mkdir -p "$S/bin" "$S/deploy"
write_launcher "$S/bin/mjpilot-serve" serve "serve"
cat > "$S/bin/mjpilot-ctl" <<'EOF'
#!/usr/bin/env bash
# 服务端控制：start|stop|status|logs（需要 systemd 且已注册 mjpilot 单元）
set -uo pipefail
UNIT="${MJPILOT_UNIT:-mjpilot}"
CTL="${MJPILOT_SYSTEMCTL:-systemctl}"
if ! command -v systemctl >/dev/null 2>&1; then
  echo "本机没有 systemd，无法托管。手动启动："
  echo '  PYTHONPATH=${PREFIX:-/usr/local}/lib python3 -m mjpilot serve --host 0.0.0.0 --port 9700 --fill-ai'
  exit 3
fi
# 注意：pipefail 下 grep -q 提前退出会让 systemctl 收到 SIGPIPE，整条管道判失败
UNITS="$($CTL list-unit-files 2>/dev/null || true)"
case "$UNITS" in
  *"${UNIT}.service"*) : ;;
  *)
    echo "未注册 ${UNIT} 服务单元；先执行 sudo bash install.sh（不要设 MJPILOT_SERVICE=0）"
    exit 4 ;;
esac
case "${1:-status}" in
  start|stop|restart|status) exec $CTL "$1" "$UNIT" ;;
  logs)
    if [ "$CTL" = "systemctl" ]; then exec journalctl -u "$UNIT" -f --no-pager; fi
    exec $CTL status "$UNIT" --no-pager --lines=30 ;;
  *) echo "用法: mjpilot-ctl {start|stop|restart|status|logs}"; exit 2 ;;
esac
EOF
chmod +x "$S/bin/mjpilot-ctl"
cp "$ROOT/deploy/server-install.sh" "$S/install.sh"
mkdir -p "$S/systemd"
cat > "$S/systemd/mjpilot.service.in" <<'EOF'
[Unit]
Description=mjpilot 四川麻将服务端
After=network.target

[Service]
Type=simple
User=@USER@
Group=@GROUP@
WorkingDirectory=@PREFIX@/lib
Environment=MJPILOT_DB=@DATA@/mjpilot.db
Environment=PYTHONUNBUFFERED=1
ExecStart=/usr/bin/env python3 -m mjpilot serve --host @HOST@ --port @PORT@ @EXTRA@
Restart=always
RestartSec=2
NoNewPrivileges=yes
PrivateTmp=yes
ProtectSystem=full
ReadWritePaths=@DATA@

[Install]
WantedBy=multi-user.target
EOF
cat > "$S/README.txt" <<'EOF'
mjpilot 服务端安装包
====================

内容
  mjpilot/            程序包（core / net / agents，不含 CLI 渲染与存储层）
  bin/mjpilot-serve   启动服务端
  bin/mjpilot-ctl     systemd 控制封装
  install.sh          安装脚本
  systemd/            服务单元模板

安装
  tar xzf mjpilot-server-*.tar.gz && cd mjpilot-server-*
  sudo bash install.sh                 # 装到 /usr/local，注册 systemd
  PREFIX=~/.local bash install.sh      # 免 sudo，只装文件不注册服务

常用
  mjpilot-serve --host 0.0.0.0 --port 9700 --fill-ai
  mjpilot-ctl status | logs

说明
  --fill-ai 让空位由电脑补齐，一个人也能开局。
  数据默认落 /var/lib/mjpilot/mjpilot.db（可用 MJPILOT_DB 覆盖）。
EOF
tar czf "$OUT/mjpilot-server-$VER.tar.gz" -C "$WORK/server" "mjpilot-server-$VER"

# ---------------- client ----------------
C="$WORK/client/mjpilot-client-$VER"
mkdir -p "$C"
copy_tree "$C" "${CLIENT_MODULES[@]}"
cp -r "$ROOT/tests/vectors" "$C/mjpilot/vectors"
mkdir -p "$C/bin"
write_launcher "$C/bin/mjpilot" "" ""
cp "$ROOT/deploy/client-install.sh" "$C/install.sh"
cat > "$C/README.txt" <<'EOF'
mjpilot 客户端安装包
====================

内容
  mjpilot/   程序包（core / net / agents / cli / store）
  bin/mjpilot 启动器
  install.sh  安装脚本

安装
  tar xzf mjpilot-client-*.tar.gz && cd mjpilot-client-*
  bash install.sh                 # 装到 ~/.local
  PREFIX=/usr/local sudo bash install.sh

常用
  mjpilot solo                              单机：三家电脑托管
  mjpilot --seed 42 solo                    固定种子可复盘
  mjpilot --screen-reader solo              屏读模式
  mjpilot join --host <服务端IP> --port 9700 --nick 你的昵称
  mjpilot replay <game_id>                  回放（需本地有库）

联网步骤
  1) 输入 c 建房，把房号发给朋友；或输入 j 加入别人房间
  2) r 准备，房主输入 s 开局
  3) 定缺：t=条 g=筒 w=万；出牌：输入 1-14；碰 p / 杠 k / 胡 h / 过 空格
EOF
tar czf "$OUT/mjpilot-client-$VER.tar.gz" -C "$WORK/client" "mjpilot-client-$VER"

# ---------------- windows client ----------------
W="$WORK/win/mjpilot-client-$VER-win"
mkdir -p "$W"
copy_tree "$W" "${CLIENT_MODULES[@]}"
cp -r "$ROOT/tests/vectors" "$W/mjpilot/vectors"
mkdir -p "$W/win"
cp "$ROOT/deploy/win/"* "$W/win/"
cp "$ROOT/deploy/win/README.txt" "$W/README.txt"
# 免安装直跑：根目录启动器（PYTHONPATH 指向包所在目录）
cp "$ROOT/deploy/win/mjpilot.bat" "$W/mjpilot.bat"   # 已是 CRLF+ASCII，禁止再用 heredoc 改写
python3 - "$W/mjpilot-run.ps1" <<'PYPS1'
import sys
lines = [
    "$ErrorActionPreference = 'Stop'",
    "$env:PYTHONPATH = $PSScriptRoot + ';' + $env:PYTHONPATH",
    "$env:PYTHONUTF8 = '1'",
    "$env:PYTHONIOENCODING = 'utf-8'",
    "try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}",
    "$py = $null",
    "foreach ($cand in @('py','python','python3')) {",
    "  $c = Get-Command $cand -ErrorAction SilentlyContinue",
    "  if ($c) {",
    "    $ok = & $c.Source -c \"import sys;print(1 if sys.version_info>=(3,10) else 0)\" 2>$null",
    "    if ($ok -eq '1') { $py = $c.Source; break }",
    "  }",
    "}",
    "if (-not $py) {",
    "  Write-Host '[ERROR] Python 3.10+ not found. See README.txt.' -ForegroundColor Red",
    "  exit 9009",
    "}",
    "& $py -m mjpilot @args",
    "exit $LASTEXITCODE",
]
data = ('\r\n'.join(lines) + '\r\n').encode('utf-8-sig')
open(sys.argv[1], 'wb').write(data)
PYPS1
rm -f "$W/win/mjpilot.bat" "$W/win/mjpilot.ps1" "$W/win/README.txt"
python3 - "$WORK/win" "$OUT/mjpilot-client-$VER-win.zip" "$VER" <<'PYZIP'
import os, sys, zipfile
src, out, ver = sys.argv[1], sys.argv[2], sys.argv[3]
root = os.path.join(src, f'mjpilot-client-{ver}-win')
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != '__pycache__']
        for name in filenames:
            full = os.path.join(dirpath, name)
            z.write(full, os.path.relpath(full, src))
print('zip ok', out)
PYZIP

# 断言：所有 .bat 必须是 CRLF + 纯 ASCII（cmd 的硬要求）
python3 - "$OUT/mjpilot-client-$VER-win.zip" <<'PYCHK'
import sys, zipfile
bad = []
for n in zipfile.ZipFile(sys.argv[1]).namelist():
    if not n.lower().endswith('.bat'):
        continue
    data = zipfile.ZipFile(sys.argv[1]).read(n)
    if b'\r\n' not in data or data.count(b'\n') != data.count(b'\r\n'):
        bad.append((n, 'not CRLF'))
    if any(b > 127 for b in data):
        bad.append((n, 'non-ASCII'))
print('bat 检查:', 'OK' if not bad else bad)
sys.exit(1 if bad else 0)
PYCHK

( cd "$OUT" && sha256sum *.tar.gz *.zip > SHA256SUMS )
echo "校验文件：$OUT/SHA256SUMS"

echo "生成："
ls -lh "$OUT"
