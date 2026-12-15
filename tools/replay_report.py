#!/usr/bin/env python3
"""tools/replay_report.py — 把一局 mjpilot 渲染日志转成 Markdown 复盘。

    python3 tools/replay_report.py ~/.local/state/mjpilot/logs/latest.log
    python3 tools/replay_report.py game.log --profiles ai_profiles.json -o 复盘.md
    python3 tools/replay_report.py game.log --stdout        # 直接打到屏幕

不传 `-o` 时，输出到日志同目录的 `<日志名>-复盘.md`；不传 `--profiles` 时，
自动找日志上一级目录里的 `ai_profiles.json`（就是 `cli/solo.py` 写档案的位置）。
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mjpilot.replay_report import build_markdown, default_profiles_path, write_report  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='把渲染日志转成 Markdown 复盘')
    ap.add_argument('log', help='一局的渲染日志（Screen 写的那份）')
    ap.add_argument('-o', '--out', default=None, help='输出文件（默认 <日志名>-复盘.md）')
    ap.add_argument('--profiles', default=None, help='档案 JSON（默认自动探测）')
    ap.add_argument('--stdout', action='store_true', help='直接打印，不落盘')
    args = ap.parse_args(argv)

    if not os.path.exists(args.log):
        print(f'[错误] 找不到日志：{args.log}', file=sys.stderr)
        return 2

    profiles = args.profiles or default_profiles_path(args.log)
    if args.stdout:
        with open(args.log, encoding='utf-8', errors='replace') as fh:
            sys.stdout.write(build_markdown(fh.read(), profiles_path=profiles,
                                            log_path=args.log))
        return 0

    path = write_report(args.log, out_path=args.out, profiles_path=profiles)
    note = '' if profiles else '（未找到 ai_profiles.json，风格/权重列留空）'
    print(f'[复盘] {path}{note}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
