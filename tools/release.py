#!/usr/bin/env python3
"""一键发布：校验 → 跑测试 → 打包 → 归档 → 写 MANIFEST → 提示 git 命令。

    python3 tools/release.py 0.2.2          # 指定版本号
    python3 tools/release.py --bump patch   # 先 bump 再发布
    python3 tools/release.py --bump patch --commit   # 连 git commit + tag 一起做
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def run(cmd, **kw):
    print('$', ' '.join(cmd) if isinstance(cmd, list) else cmd)
    r = subprocess.run(cmd, cwd=ROOT, shell=isinstance(cmd, str), **kw)
    if r.returncode:
        raise SystemExit(f'失败（{r.returncode}）：{cmd}')
    return r


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 16), b''):
            h.update(chunk)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('version', nargs='?', help='目标版本号，如 0.2.2')
    ap.add_argument('--bump', choices=['major', 'minor', 'patch'])
    ap.add_argument('--skip-tests', action='store_true')
    ap.add_argument('--commit', action='store_true', help='自动 git commit + tag')
    ap.add_argument('--force-tag', action='store_true', help='允许覆盖同名标签（重打同一版本时用）')
    args = ap.parse_args(argv)

    if args.bump:
        run([sys.executable, 'tools/changelog.py', 'bump', args.bump])
    if args.version:
        from tools.changelog import write_version  # noqa
    # 读取当前版本
    from importlib import reload
    import mjpilot
    reload(mjpilot)
    ver = mjpilot.__version__
    if args.version and args.version != ver:
        print(f'提示：命令行给了 {args.version}，但 __version__ 是 {ver}，以 __version__ 为准')

    run([sys.executable, 'tools/changelog.py', 'check'])
    run([sys.executable, 'tools/changelog.py', 'render'])
    if not args.skip_tests:
        run([sys.executable, '-m', 'mjpilot.tests.run_all'])

    run(['bash', 'deploy/build_packages.sh'])

    out = os.path.join(ROOT, 'releases', f'v{ver}')
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(os.path.join(ROOT, 'dist')):
        if ver in name and name.endswith(('.tar.gz', '.zip')):
            shutil.copy2(os.path.join(ROOT, 'dist', name), out)

    src = os.path.join(out, f'mjpilot-{ver}-src.tar.gz')
    run(['tar', 'czf', src,
         '--exclude=dist', '--exclude=releases',
         '--exclude=*.pyc', '--exclude=__pycache__', '--exclude=mjpilot.db',
         '--exclude=models', '--exclude=refs',
         'mjpilot', 'deploy', 'design', 'docs', 'tools', 'qa',
         'rules_v7.md', 'README.md', 'CHANGELOG.md', 'changelog.jsonl'])

    # 快照必须自洽：解到临时目录里跑一遍 changelog 校验（引用到的文件都得在包里）
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['tar', 'xzf', src, '-C', tmp], check=True)
        r = subprocess.run([sys.executable, 'tools/changelog.py', 'check'],
                           cwd=tmp, capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('发布快照自检失败（changelog 引用了未打包的文件）：\n'
                             + r.stdout + r.stderr)
        print('快照自检通过：changelog 引用完整')

    files = sorted(f for f in os.listdir(out) if f.endswith(('.tar.gz', '.zip')))
    with open(os.path.join(out, 'SHA256SUMS'), 'w', encoding='utf-8') as fh:
        for f in files:
            fh.write(f'{sha256(os.path.join(out, f))}  {f}\n')

    import platform
    entries = [l for l in open(os.path.join(ROOT, 'changelog.jsonl'), encoding='utf-8') if l.strip()]
    group = [l for l in entries if f'"version": "{ver}"' in l]
    man = [f'# mjpilot v{ver} — 发布存档', '',
           f'- 版本：**{ver}**',
           f'- 打标时间：{time.strftime("%Y-%m-%d %H:%M:%S %Z")}',
           f'- 构建机：{platform.system()} {platform.release()} · {platform.python_version()}',
           '- 运行依赖：仅 Python 3.10+ 标准库，无第三方包',
           f'- 本版变更条目：{len(group)} 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）', '',
           '## 交付物', '', '| 文件 | 大小 | sha256 |', '|---|---|---|']
    for f in files:
        p = os.path.join(out, f)
        man.append(f'| `{f}` | {os.path.getsize(p)//1024}K | `{sha256(p)}` |')
    man += ['', '## 校验', '', '```bash', f'cd releases/v{ver} && sha256sum -c SHA256SUMS', '```', '',
            '## 部署落点', '',
            '| 目标 | 方式 | 落点 |', '|---|---|---|',
            '| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |',
            '| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |',
            '| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\\mjpilot` |']
    open(os.path.join(out, 'MANIFEST.md'), 'w', encoding='utf-8').write('\n'.join(man) + '\n')

    print(f'\n发布目录：{out}')
    print(f'文件：{files}')

    if args.commit:
        run(['git', 'add', '-A'])
        r = subprocess.run(['git', 'commit', '-m', f'release: v{ver}'], cwd=ROOT,
                           capture_output=True, text=True)
        if r.returncode and 'nothing to commit' not in (r.stdout + r.stderr):
            raise SystemExit(f'git commit 失败：{r.stdout}{r.stderr}')
        existing = subprocess.run(['git', 'tag', '-l', f'v{ver}'], cwd=ROOT,
                                  capture_output=True, text=True).stdout.strip()
        if existing and not args.force_tag:
            print(f'标签 v{ver} 已存在；若确认要覆盖重打，加 --force-tag')
        else:
            run(['git', 'tag', '-f', '-a', f'v{ver}', '-m', f'v{ver}'])
            print(f'已提交并打标签 v{ver}')
    else:
        print('\n下一步：')
        print(f'  git add -A && git commit -m "release: v{ver}"')
        print(f'  git tag -a v{ver} -m "v{ver}"')
    return 0


if __name__ == '__main__':
    sys.exit(main())
