#!/usr/bin/env python3
"""构建 MjpilotGate.app 的资源布局（不负责编译可执行文件；由 build_ios.sh 调 swiftc/clang）。

按 Python-Apple-support `Python.xcframework/build/utils.sh` 的约定，把一个 slice 的
Python.framework + stdlib + lib-dynload 组装进 <App.app>：

  <App.app>/
    MjpilotGate                 ← 由 build_ios.sh 编译链接（本脚本先留空）
    Info.plist
    Frameworks/
      Python.framework/{Python,Info.plist}      动态 CPython（b15 的 iOS 包只有动态库，没有 .a）
      <mod>.framework/{<mod>,Info.plist,<mod>.origin}   lib-dynload/*.so 转成的框架（iOS 只允许从 Frameworks 加载代码）
    python/lib/python3.12/       解包 stdlib（裁剪 test/tkinter/idlelib/... 等非运行时必需目录）
    python/lib/python3.12/lib-dynload/<mod>.cpython-312-<platform>.fwork  ← 文本占位，指向 Frameworks/<mod>.framework/<mod>
    app/mjpilot/ + app/mjpilot/vectors/ + app/mjpilot_embed_runtime.py
    app/... 的 sys.executable 目录即 <App.app>，CPython 的 AppleFrameworkLoader 用它解析 .fwork / .origin。

用法：build_ios_bundle.py --slice {device,simulator} [--out <App.app>] [--modules ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

SPIKE = Path(__file__).resolve().parent.parent
HANDOFF = SPIKE.parents[1]
TOOLCHAIN = HANDOFF / '.toolchain'
XCFW = TOOLCHAIN / 'dist/ios/Python.xcframework'

# 主机 Gate 实测实际加载过的扩展模块（macOS 侧 sys.modules 里 __file__ 以 .so 结尾的模块，
# 去掉仅 macOS 才需要的项后为 12 个）。其中 5 个是必需的（空 lib-dynload 实测）：
#   math（pathlib→urllib.parse→math）、_random、_sha2、zlib（agents.profiles）、_sqlite3（store.db→sqlite3）。
# 其余 7 个是同一条导入链上被加载的模块（_json 等），一并转换以保证行为与主机一致。
# 若后续联网层需要 _socket/_ssl/_hashlib 等，把模块名加进 --modules 即可（utils.sh 同样逐个转框架）。
DEFAULT_MODULES = [
    '_bisect', '_bz2', '_datetime', '_json', '_lzma', '_opcode', '_random',
    '_sha2', '_socket', '_sqlite3', '_ssl', '_uuid', 'math', 'zlib',
]

# 不进 App 的 stdlib 目录（运行时/离线单机 bridge 不需要；保留 email/http/urllib/asyncio 供后续联网层）。
EXCLUDE_STDLIB = {
    'test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'venv', 'lib2to3',
    'pydoc_data', 'curses', 'dbm', 'unittest', 'multiprocessing', 'ctypes',
    'wsgiref', 'xml', 'xmlrpc', 'lib-dynload', 'site-packages', '__pycache__',
    'turtle.py', 'turtledemo',
}

# 等价于官方 build/utils.sh install_dylib：复制 iOS-dylib-Info-template.plist，仅替换
# CFBundleExecutable / CFBundleIdentifier（官方模板的 CFBundlePackageType 就是 APPL；保持一致，未改动）。
EXT_INFO_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>CFBundleDevelopmentRegion</key>
\t<string>en</string>
\t<key>CFBundleExecutable</key>
\t<string>{name}</string>
\t<key>CFBundleIdentifier</key>
\t<string>{bundle_id}</string>
\t<key>CFBundleInfoDictionaryVersion</key>
\t<string>6.0</string>
\t<key>CFBundleName</key>
\t<string>{name}</string>
\t<key>CFBundlePackageType</key>
\t<string>APPL</string>
\t<key>CFBundleShortVersionString</key>
\t<string>1.0</string>
\t<key>CFBundleSupportedPlatforms</key>
\t<array>
\t\t<string>iPhoneOS</string>
\t</array>
\t<key>CFBundleVersion</key>
\t<string>1</string>
\t<key>MinimumOSVersion</key>
\t<string>{minos}</string>
</dict>
</plist>
"""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def dir_size(path: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            p = Path(root) / name
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
    return total


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--slice', choices=['device', 'simulator'], required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--modules', default=','.join(DEFAULT_MODULES))
    ap.add_argument('--minos', default='13.0')
    args = ap.parse_args()

    device = args.slice == 'device'
    platform = 'iphoneos' if device else 'iphonesimulator'
    slice_dir = XCFW / ('ios-arm64' if device else 'ios-arm64_x86_64-simulator')
    lib_dir = slice_dir / 'lib-arm64/python3.12'
    out = Path(args.out) if args.out else (
        TOOLCHAIN / 'build' / ('ios' if device else 'ios-sim') / 'MjpilotGate.app')
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    modules = [m.strip() for m in args.modules.split(',') if m.strip()]
    manifest: dict = {
        'slice': args.slice, 'platform': platform, 'app': str(out),
        'python_apple_support': '3.12-b15', 'cpython': '3.12.10',
        'modules': modules, 'frameworks': [], 'fwork': [],
    }

    # ---- 1. Frameworks/Python.framework（动态；只带运行时需要的 Python + Info.plist，不带 Headers） ----
    fw = out / 'Frameworks/Python.framework'
    fw.mkdir(parents=True)
    shutil.copy2(slice_dir / 'Python.framework/Python', fw / 'Python')
    shutil.copy2(slice_dir / 'Python.framework/Info.plist', fw / 'Info.plist')
    os.chmod(fw / 'Python', 0o755)
    manifest['python_framework'] = {
        'binary': 'Frameworks/Python.framework/Python',
        'size': (fw / 'Python').stat().st_size,
        'sha256': sha256(fw / 'Python'),
    }

    # ---- 2. stdlib（解包目录） ----
    stdlib = out / 'python/lib/python3.12'
    stdlib.mkdir(parents=True)

    def ignore(directory, names):
        if Path(directory) == XCFW / 'lib/python3.12':
            return [n for n in names if n in EXCLUDE_STDLIB]
        return [n for n in names if n == '__pycache__' or n.endswith('.pyc')]

    shutil.copytree(XCFW / 'lib/python3.12', stdlib, ignore=ignore, dirs_exist_ok=True)
    # lib-arm64/python3.12/_sysconfigdata__ios_arm64-<platform>.py（官方 install_stdlib 也会拷）
    for p in lib_dir.glob('_sysconfigdata*.py'):
        shutil.copy2(p, stdlib / p.name)
    dynload = stdlib / 'lib-dynload'
    dynload.mkdir(exist_ok=True)
    manifest['stdlib'] = {
        'dir': 'python/lib/python3.12',
        'files': sum(len(f) for _r, _d, f in os.walk(stdlib)),
        'size': dir_size(stdlib),
        'excluded': sorted(x for x in EXCLUDE_STDLIB if (XCFW / 'lib/python3.12' / x).exists()),
    }

    # ---- 3. lib-dynload/*.so -> Frameworks/<mod>.framework + .fwork/.origin（官方 utils.sh install_dylib 的等价物） ----
    src_dyn = lib_dir / 'lib-dynload'
    for mod in modules:
        src = src_dyn / f'{mod}.cpython-312-{platform}.so'
        if not src.is_file():
            raise SystemExit(f'missing extension module in {platform} slice: {src}')
        fw_dir = out / 'Frameworks' / f'{mod}.framework'
        fw_dir.mkdir(parents=True)
        shutil.copy2(src, fw_dir / mod)
        os.chmod(fw_dir / mod, 0o755)
        bundle_id = 'com.mjpilot.gate.ext.' + mod.replace('_', '-').lstrip('-')
        (fw_dir / 'Info.plist').write_text(
            EXT_INFO_TEMPLATE.format(name=mod, bundle_id=bundle_id, minos=args.minos), encoding='utf-8')
        fw_folder = f'Frameworks/{mod}.framework/{mod}'
        fwork_name = f'{mod}.cpython-312-{platform}.fwork'
        # 占位文件：内容 = 相对 <App.app> 的真实框架二进制路径（CPython AppleFrameworkLoader 读取）
        (dynload / fwork_name).write_text(fw_folder + '\n', encoding='utf-8')
        # 反向引用：内容 = 相对 <App.app> 的 .fwork 路径（AppleFrameworkLoader 设置 module.__file__ 用）
        (fw_dir / f'{mod}.origin').write_text(
            f'python/lib/python3.12/lib-dynload/{fwork_name}\n', encoding='utf-8')
        manifest['frameworks'].append({
            'module': mod,
            'binary': fw_folder,
            'binary_size': (fw_dir / mod).stat().st_size,
            'binary_sha256': sha256(fw_dir / mod),
            'source': str(src.relative_to(XCFW)),
            'fwork': f'python/lib/python3.12/lib-dynload/{fwork_name}',
        })
        manifest['fwork'].append({
            'fwork': f'python/lib/python3.12/lib-dynload/{fwork_name}',
            'points_to': fw_folder,
        })

    # ---- 4. App 代码：app/mjpilot + 包内 vectors + mjpilot_embed_runtime.py ----
    subprocess.run([str(SPIKE / 'scripts/stage_app_resources.sh'), str(out / 'app')], check=True)
    manifest['app_code'] = {'dir': 'app', 'size': dir_size(out / 'app')}

    # ---- 5. Info.plist ----
    shutil.copy2(SPIKE / 'ios/MjpilotGate-Info.plist', out / 'Info.plist')
    plist = plistlib.loads((out / 'Info.plist').read_bytes())
    assert plist['CFBundleExecutable'] == 'MjpilotGate'
    assert plist['MinimumOSVersion'] == args.minos

    manifest['bundle_size_bytes_before_executable'] = dir_size(out)
    manifest['bundle_size_mb_before_executable'] = round(dir_size(out) / 1e6, 2)
    manifest_path = Path(str(out) + '.manifest.json')
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print(f'bundled [{args.slice}] -> {out}')
    print(f'  Python.framework: {(fw / "Python").stat().st_size / 1e6:.2f} MB')
    print(f'  stdlib:           {manifest["stdlib"]["size"] / 1e6:.2f} MB ({manifest["stdlib"]["files"]} files)')
    print(f'  extension frameworks: {len(modules)} (.so total {sum(x["binary_size"] for x in manifest["frameworks"]) / 1e6:.2f} MB)')
    print(f'  app code:         {manifest["app_code"]["size"] / 1e6:.2f} MB')
    print(f'  bundle before exe:{manifest["bundle_size_mb_before_executable"]:.2f} MB -> {manifest_path}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
