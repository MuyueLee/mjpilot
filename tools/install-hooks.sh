#!/usr/bin/env bash
# 安装 git 钩子（钩子本身不入库，脚本入库，clone 后跑一次即可）
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ln -sf "$root/tools/pre-commit" "$root/.git/hooks/pre-commit"
chmod +x "$root/.git/hooks/pre-commit"
echo "已安装 pre-commit 钩子 → $root/.git/hooks/pre-commit"
