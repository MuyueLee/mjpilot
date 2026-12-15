#!/usr/bin/env python3
"""结构化变更日志工具（AI 可读）。

真源是 `changelog.jsonl`：一行一条 JSON，字段固定，便于程序读取与校验。
`CHANGELOG.md` 由 `render` 从它生成，人读；两者不会漂移。

用法：
    python3 tools/changelog.py add --kind fix --area core/state --severity high \
        --summary "…" [--detail "…"] [--files a.py b.py] [--tests t.py] [--breaking]
    python3 tools/changelog.py render          # 重新生成 CHANGELOG.md
    python3 tools/changelog.py check           # 校验 schema / 版本号 / 路径
    python3 tools/changelog.py show 0.2.1      # 按版本打印
    python3 tools/changelog.py since 0.2.0     # 打印某版本之后的条目
    python3 tools/changelog.py bump patch      # 版本号 +1 并开新段
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSONL = os.path.join(ROOT, 'changelog.jsonl')
MD = os.path.join(ROOT, 'CHANGELOG.md')
INIT = os.path.join(ROOT, 'mjpilot', '__init__.py')

KINDS = ('added', 'changed', 'fixed', 'removed', 'security', 'docs', 'test', 'build')
SEVERITIES = ('blocker', 'high', 'medium', 'low', 'info')
REQUIRED = ('ts', 'version', 'kind', 'area', 'severity', 'summary')
KIND_CN = {'added': '新增', 'changed': '变更', 'fixed': '修复', 'removed': '移除',
           'security': '安全', 'docs': '文档', 'test': '测试', 'build': '构建'}


def read_version() -> str:
    text = open(INIT, encoding='utf-8').read()
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)', text)
    if not m:
        raise SystemExit('找不到 __version__')
    return m.group(1)


def write_version(v: str) -> None:
    text = open(INIT, encoding='utf-8').read()
    text = re.sub(r'(__version__\s*=\s*)["\'][^"\']+["\']', rf'\1"{v}"', text)
    open(INIT, 'w', encoding='utf-8').write(text)


def load() -> list[dict]:
    if not os.path.exists(JSONL):
        return []
    out = []
    with open(JSONL, encoding='utf-8') as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SystemExit(f'changelog.jsonl 第 {i} 行不是合法 JSON: {e}')
    return out


def _vkey(v: str) -> tuple:
    return tuple(int(x) for x in re.split(r'[.\-]', v)[:3])


def add(args) -> int:
    version = args.version or read_version()
    entry = {
        'ts': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'version': version,
        'kind': args.kind,
        'area': args.area,
        'severity': args.severity,
        'summary': args.summary.strip(),
        'detail': (args.detail or '').strip(),
        'files': list(args.files or []),
        'tests': list(args.tests or []),
        'breaking': bool(args.breaking),
    }
    if entry['kind'] not in KINDS:
        raise SystemExit(f'kind 必须是 {KINDS}')
    if entry['severity'] not in SEVERITIES:
        raise SystemExit(f'severity 必须是 {SEVERITIES}')
    with open(JSONL, 'a', encoding='utf-8') as f:
        f.write(json.dumps(entry, ensure_ascii=False) + '\n')
    print(f'已记录 {entry["version"]} · {entry["kind"]} · {entry["summary"][:40]}')
    return render(None)


def render(_args) -> int:
    entries = load()
    versions = sorted({e['version'] for e in entries}, key=_vkey, reverse=True)
    lines = ['# 变更记录', '',
             '> 本文件由 `tools/changelog.py render` 从 `changelog.jsonl` 生成，**不要手改**。',
             '> 新增条目：`python3 tools/changelog.py add --kind fix --area <模块> '
             '--severity <级别> --summary "..."`',
             '']
    for v in versions:
        group = [e for e in entries if e['version'] == v]
        first = min(e['ts'] for e in group)
        lines.append(f'## v{v} — {first[:10]}')
        lines.append('')
        lines.append(f'共 {len(group)} 条。')
        lines.append('')
        for kind in KINDS:
            items = [e for e in group if e['kind'] == kind]
            if not items:
                continue
            lines.append(f'### {KIND_CN[kind]}（{kind}）')
            lines.append('')
            for e in items:
                sev = '' if e['severity'] == 'info' else f" `{e['severity']}`"
                brk = ' **BREAKING**' if e.get('breaking') else ''
                lines.append(f"- `{e['area']}`{sev}{brk} {e['summary']}")
                if e.get('detail'):
                    lines.append(f"  - {e['detail']}")
                if e.get('files'):
                    lines.append('  - 文件：' + '、'.join(f'`{x}`' for x in e['files']))
                if e.get('tests'):
                    lines.append('  - 测试：' + '、'.join(f'`{x}`' for x in e['tests']))
            lines.append('')
    open(MD, 'w', encoding='utf-8').write('\n'.join(lines).rstrip() + '\n')
    print(f'已生成 {MD}（{len(entries)} 条，{len(versions)} 个版本）')
    return 0


def check(_args) -> int:
    entries = load()
    problems = []
    for i, e in enumerate(entries, 1):
        missing = [k for k in REQUIRED if k not in e or e[k] in ('', None)]
        if missing:
            problems.append(f'第 {i} 条缺字段 {missing}')
        if e.get('kind') not in KINDS:
            problems.append(f'第 {i} 条 kind 非法：{e.get("kind")}')
        if e.get('severity') not in SEVERITIES:
            problems.append(f'第 {i} 条 severity 非法：{e.get("severity")}')
        for key in ('files', 'tests'):
            for p in e.get(key) or []:
                if not os.path.exists(os.path.join(ROOT, p)):
                    problems.append(f'第 {i} 条 {key} 指向不存在的路径：{p}')
    if entries:
        newest = max((e['version'] for e in entries), key=_vkey)
        cur = read_version()
        if newest != cur:
            problems.append(f'最新条目版本 {newest} 与 __version__ {cur} 不一致')
        # 版本号必须单调不降（按出现顺序）
        seen = []
        for e in entries:
            if not seen or seen[-1] != e['version']:
                seen.append(e['version'])
        if seen != sorted(seen, key=_vkey):
            problems.append(f'版本段落顺序不是递增：{seen}')
    if problems:
        print('changelog 校验失败：')
        for p in problems:
            print('  -', p)
        return 1
    print(f'changelog 校验通过：{len(entries)} 条，当前版本 {read_version()}')
    return 0


def show(args) -> int:
    entries = load()
    if args.version:
        entries = [e for e in entries if e['version'] == args.version]
    for e in entries:
        print(json.dumps(e, ensure_ascii=False))
    return 0


def since(args) -> int:
    base = _vkey(args.version)
    out = [e for e in load() if _vkey(e['version']) > base]
    for e in out:
        print(json.dumps(e, ensure_ascii=False))
    print(f'# {len(out)} 条晚于 v{args.version}')
    return 0


def bump(args) -> int:
    cur = read_version()
    major, minor, patch = (list(_vkey(cur)) + [0, 0, 0])[:3]
    if args.part == 'major':
        major, minor, patch = major + 1, 0, 0
    elif args.part == 'minor':
        minor, patch = minor + 1, 0
    else:
        patch += 1
    new = f'{major}.{minor}.{patch}'
    write_version(new)
    print(f'版本号 {cur} → {new}（记得为它补 changelog 条目）')
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog='changelog', description='结构化变更日志')
    sub = p.add_subparsers(dest='cmd', required=True)

    a = sub.add_parser('add', help='追加一条变更')
    a.add_argument('--kind', required=True, choices=KINDS)
    a.add_argument('--area', required=True, help='模块或主题，如 core/state、cli')
    a.add_argument('--severity', default='info', choices=SEVERITIES)
    a.add_argument('--summary', required=True)
    a.add_argument('--detail', default='')
    a.add_argument('--files', nargs='*', default=[])
    a.add_argument('--tests', nargs='*', default=[])
    a.add_argument('--breaking', action='store_true')
    a.add_argument('--version', default=None, help='默认取 __version__')
    a.set_defaults(func=add)

    sub.add_parser('render', help='从 jsonl 生成 CHANGELOG.md').set_defaults(func=render)
    sub.add_parser('check', help='校验 schema / 版本 / 路径').set_defaults(func=check)

    s = sub.add_parser('show', help='打印条目'); s.add_argument('version', nargs='?')
    s.set_defaults(func=show)

    sc = sub.add_parser('since', help='打印某版本之后的条目'); sc.add_argument('version')
    sc.set_defaults(func=since)

    b = sub.add_parser('bump', help='提升版本号'); b.add_argument('part', choices=['major', 'minor', 'patch'])
    b.set_defaults(func=bump)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(main())
