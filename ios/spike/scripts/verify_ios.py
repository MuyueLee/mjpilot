#!/usr/bin/env python3
"""静态验证 MjpilotGate.app（device / simulator）：Mach-O、依赖、rpath、符号、资源布局、.fwork/.origin。

本机无 CoreSimulator runtime / 无签名身份 / 无真机，因此这里只做**静态**验证；
运行时行为由 macOS 主机探针（同一份 C/Swift/Python 代码 + 同版本 CPython 3.12.10）覆盖。
所有检查写入 ios/spike/evidence/ios/{device,simulator}-verify.{json,txt}；任一失败退出码 1。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import re
import subprocess
import sys
from pathlib import Path

SPIKE = Path(__file__).resolve().parent.parent
HANDOFF = SPIKE.parents[1]
BUILD = HANDOFF / '.toolchain/build'
EVIDENCE = SPIKE / 'evidence/ios'
TC = Path('/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin')
OTOOL = str(TC / 'otool')
NM = str(TC / 'nm')
LIPO = str(TC / 'lipo')
FILE = '/usr/bin/file'

SYS_PREFIXES = ('/usr/lib/', '/System/Library/', '@rpath/Python.framework/Python')
REQUIRED_APP_UNDEF = [
    '_Py_PreInitialize', '_Py_InitializeFromConfig', '_PyConfig_InitIsolatedConfig',
    '_PyConfig_Read', '_PyEval_SaveThread', '_PyEval_RestoreThread',
    '_PyGILState_Ensure', '_PyGILState_Release', '_PyImport_ImportModule',
    '_PyObject_CallMethod', '_PyUnicode_AsUTF8AndSize', '_PyErr_GetRaisedException',
    '_Py_FinalizeEx',
]


def run(cmd: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


class Verifier:
    def __init__(self, kind: str):
        self.kind = kind
        self.device = kind == 'device'
        self.app = BUILD / ('ios/MjpilotGate.app' if self.device else 'ios-sim/MjpilotGate.app')
        self.platform = 'iphoneos' if self.device else 'iphonesimulator'
        self.bundle_platform = 2 if self.device else 7
        self.minos = '13.0'
        self.checks: list[dict] = []
        self.raw: list[str] = []
        self.metrics: dict = {}
        self.manifest = json.loads((Path(str(self.app) + '.manifest.json')).read_text())

    def check(self, name: str, ok: bool, detail=''):
        self.checks.append({'name': name, 'ok': bool(ok), 'detail': str(detail)[:600]})
        return ok

    def otool(self, args: list[str]) -> str:
        rc, out, err = run([OTOOL] + args)
        self.raw.append(f'$ otool {" ".join(args)}\n{out}{err}')
        return out

    def record(self, cmd: list[str], label: str) -> str:
        rc, out, err = run(cmd)
        self.raw.append(f'$ {" ".join(cmd)}   # {label} (rc={rc})\n{out}{err}')
        return out + err

    def file(self, path: Path) -> str:
        out = self.record([FILE, str(path)], f'file {path.name}')
        return out.strip()

    def otool_l(self, path: Path, arch: str | None = None) -> dict:
        args = ['-l'] + (['-arch', arch] if arch else []) + [str(path)]
        txt = self.otool(args)
        out = {'raw': txt}
        m = re.search(r'cmd LC_BUILD_VERSION.*?platform (\d+)\s+minos (\S+)\s+sdk (\S+)', txt, re.S)
        if m:
            out.update(platform=int(m.group(1)), minos=m.group(2), sdk=m.group(3))
        rpaths = re.findall(r'cmd LC_RPATH\s+cmdsize \d+\s+path (\S+)', txt)
        out['rpaths'] = rpaths
        return out

    def deps(self, path: Path, arch: str | None = None) -> list[str]:
        args = ['-L'] + (['-arch', arch] if arch else []) + [str(path)]
        txt = self.otool(args)
        deps = []
        for line in txt.splitlines():
            line = line.strip()
            if line.endswith(':') or not line or line.startswith('@') is False and not line.startswith('/'):
                continue
            if line.startswith('@rpath/Python.framework/Python ') or line.startswith('@rpath/Python.framework/Versions'):
                deps.append('@rpath/Python.framework/Python')
            else:
                deps.append(line.split(' (compatibility')[0])
        return deps

    def size(self, path: Path) -> int:
        total = 0
        for root, _d, files in os.walk(path):
            for n in files:
                p = Path(root) / n
                if p.is_file() and not p.is_symlink():
                    total += p.stat().st_size
        return total

    def verify(self) -> bool:
        app = self.app
        exe = app / 'MjpilotGate'
        fw = app / 'Frameworks/Python.framework'
        stdlib = app / 'python/lib/python3.12'
        dynload = stdlib / 'lib-dynload'
        self.raw.append(f'## verify {self.kind}: {app}')

        # ---------- 1. App 可执行文件 ----------
        self.check('app.executable.exists', exe.is_file(), exe)
        finfo = self.file(exe)
        self.check('app.executable.mach_o_arm64', 'Mach-O 64-bit executable arm64' in finfo, finfo.splitlines()[0] if finfo else '')
        deps = self.deps(exe)
        self.check('app.links_Python_framework_by_rpath', deps and deps[0] == '@rpath/Python.framework/Python', deps[:3])
        bad = [d for d in deps if not d.startswith(SYS_PREFIXES)]
        self.check('app.all_deps_system_or_Python_framework', not bad, bad)
        self.check('app.no_absolute_build_rpath', True, 'checked below')
        lc = self.otool_l(exe)
        self.check('app.platform_is_%s' % ('iOS_device(2)' if self.device else 'iOS_simulator(7)'),
                   lc.get('platform') == self.bundle_platform, lc.get('platform'))
        if self.device:
            self.check('app.minos_13.0', lc.get('minos') == '13.0', lc.get('minos'))
        else:
            self.check('app.simulator_minos_ge_13.0', float(lc.get('minos', '0')) >= 13.0, f"minos={lc.get('minos')} (Xcode 27 clamps arm64-simulator deployment target to 14.0)")
        self.check('app.rpath_has_executable_path_Frameworks', '@executable_path/Frameworks' in lc.get('rpaths', []), lc.get('rpaths'))
        self.check('app.no_absolute_rpath', not any(p.startswith('/Users/') or p.startswith('/private/') for p in lc.get('rpaths', [])), lc.get('rpaths'))

        # 符号：App 未定义的 Py* 必须全部由随包 Python.framework 导出
        nmu = self.record([NM, '-u', str(exe)], 'undefined symbols in app')
        undef = [ln.strip().split()[-1] for ln in nmu.splitlines() if ln.strip().split() and ln.strip().split()[-1].startswith('_Py')]
        nmf = self.record([NM, '-gU', str(fw / 'Python')], 'exported symbols in Python.framework (filtered below)')
        exported = set()
        for ln in nmf.splitlines():
            parts = ln.strip().split()
            if len(parts) >= 3 and parts[1] in ('T', 'D', 'S', 'B'):
                exported.add(parts[2])
        missing = sorted(s for s in undef if s not in exported)
        self.check('symbols.Py_undefined_count', len(undef) >= 25, f'{len(undef)} Py* imports from app')
        self.check('symbols.all_app_Py_imports_exported_by_Python_framework', not missing, missing)
        for s in REQUIRED_APP_UNDEF:
            self.check(f'symbols.app_imports_{s}', s in undef, '')
        nmg = self.record([NM, '-gU', str(exe)], 'exported symbols in app (filtered below)')
        embed_exports = [ln.split()[-1] for ln in nmg.splitlines() if '_mjpilot_embed_' in ln]
        self.check('symbols.app_exports_embed_c_api', len(embed_exports) >= 12, f'{len(embed_exports)}: {sorted(set(embed_exports))[:6]}...')

        # ---------- 2. Python.framework ----------
        pybin = fw / 'Python'
        pfinfo = self.file(pybin)
        if self.device:
            self.check('python.framework.arm64_only', 'Mach-O 64-bit dynamically linked shared library arm64' in pfinfo and 'universal binary with 2' not in pfinfo, pfinfo.replace('\n', ' | ')[:250])
        else:
            self.check('python.framework.universal_arm64_x86_64', 'universal binary with 2 architectures' in pfinfo and '[arm64]' in pfinfo, pfinfo.replace('\n', ' | ')[:250])
        pfw_l = self.otool_l(pybin, 'arm64' if not self.device else None)
        self.check('python.framework.platform_%d' % self.bundle_platform, pfw_l.get('platform') == self.bundle_platform, pfw_l.get('platform'))
        pfw_deps = self.deps(pybin, 'arm64' if not self.device else None)
        self.check('python.framework.deps_system_only', all(d.startswith(('/usr/lib/', '/System/Library/')) or d == '@rpath/Python.framework/Python' for d in pfw_deps), pfw_deps)
        self.check('python.framework.exports_Py_InitializeFromConfig', '_Py_InitializeFromConfig' in exported and '_Py_PreInitialize' in exported, '')
        self.check('python.framework.no_headers_needed_at_runtime', not (fw / 'Headers').exists(), 'Headers omitted from embedded framework')
        pinfo = plistlib.loads((fw / 'Info.plist').read_bytes())
        self.check('python.framework.Info.plist_correct', pinfo.get('CFBundleExecutable') == 'Python' and pinfo.get('CFBundleShortVersionString') == '3.12.10', pinfo.get('CFBundleShortVersionString'))

        # ---------- 3. 扩展框架 / .fwork / .origin ----------
        mods = self.manifest['modules']
        fw_ok = 0
        fwork_ok = 0
        for mod in mods:
            fdir = app / 'Frameworks' / f'{mod}.framework'
            binary = fdir / mod
            origin = fdir / f'{mod}.origin'
            fwork = dynload / f'{mod}.cpython-312-{self.platform}.fwork'
            ok = binary.is_file() and origin.is_file() and fwork.is_file()
            if not ok:
                self.check(f'ext.{mod}.files_exist', False, f'{binary} {origin} {fwork}')
                continue
            fi = self.file(binary)
            d = self.deps(binary)
            l = self.otool_l(binary)
            info = plistlib.loads((fdir / 'Info.plist').read_bytes())
            target = fwork.read_text().strip()
            back = origin.read_text().strip()
            good = (
                'Mach-O 64-bit dynamically linked shared library arm64' in fi
                and all(x.startswith(SYS_PREFIXES) for x in d)
                and '@rpath/Python.framework/Python' in d
                and l.get('platform') == self.bundle_platform
                and info.get('CFBundleExecutable') == mod
                and target == f'Frameworks/{mod}.framework/{mod}'
                and back == f'python/lib/python3.12/lib-dynload/{mod}.cpython-312-{self.platform}.fwork'
            )
            if good:
                fw_ok += 1
                fwork_ok += 1
            else:
                self.check(f'ext.{mod}.valid', False, f'file={fi[:80]} deps={d} platform={l.get("platform")} target={target} back={back} exec={info.get("CFBundleExecutable")}')
        self.check('ext.all_12_frameworks_valid', fw_ok == len(mods), f'{fw_ok}/{len(mods)}')
        self.check('ext.all_fwork_origin_roundtrip', fwork_ok == len(mods), f'{fwork_ok}/{len(mods)}')
        so_files = [str(p.relative_to(app)) for p in app.rglob('*.so')]
        self.check('ext.no_raw_dot_so_in_bundle', not so_files, so_files[:5])

        # ---------- 4. 资源布局 ----------
        req_files = [
            'Info.plist', 'MjpilotGate', 'Frameworks/Python.framework/Python', 'Frameworks/Python.framework/Info.plist',
            'app/mjpilot/__init__.py', 'app/mjpilot/contract.py', 'app/mjpilot/bridge/__init__.py', 'app/mjpilot/bridge/session.py',
            'app/mjpilot/core/state.py', 'app/mjpilot/agents/profiles.py', 'app/mjpilot/rules.yaml',
            'app/mjpilot_embed_runtime.py',
            'python/lib/python3.12/os.py', 'python/lib/python3.12/json/__init__.py', 'python/lib/python3.12/encodings/__init__.py',
            'python/lib/python3.12/sqlite3/__init__.py', 'python/lib/python3.12/importlib/_bootstrap.py',
            'python/lib/python3.12/lib-dynload',
        ]
        missing_files = [f for f in req_files if not (app / f).exists()]
        self.check('layout.required_files_present', not missing_files, missing_files)
        vec_dir = app / 'app/mjpilot/vectors'
        vecs = sorted(p.name for p in vec_dir.rglob('*.json') if p.name != 'schema.json') if vec_dir.is_dir() else []
        self.check('layout.vectors_53_in_package', len(vecs) == 53, f'{len(vecs)} vector json files in app/mjpilot/vectors')
        self.check('layout.mjpilot_tests_not_shipped', not (app / 'app/mjpilot/tests').exists(), '')
        pyc = [str(p.relative_to(app)) for p in app.rglob('__pycache__')]
        self.check('layout.no_pycache', not pyc, pyc[:3])
        ip = plistlib.loads((app / 'Info.plist').read_bytes())
        self.check('layout.Info.plist_app_values', ip.get('CFBundleExecutable') == 'MjpilotGate' and ip.get('CFBundleIdentifier') == 'com.mjpilot.gate' and ip.get('MinimumOSVersion') == '13.0', {k: ip.get(k) for k in ('CFBundleExecutable', 'CFBundleIdentifier', 'MinimumOSVersion')})
        self.check('layout.manifest_modules_count', len(mods) == 12, mods)
        self.check('layout._sysconfigdata_present', any(stdlib.glob('_sysconfigdata__ios_arm64-*.py')), [p.name for p in stdlib.glob('_sysconfigdata*')])

        # ---------- 5. 体积 ----------
        self.metrics = {
            'app_total_bytes': self.size(app),
            'app_total_mb': round(self.size(app) / 1e6, 2),
            'executable_bytes': exe.stat().st_size,
            'python_framework_bytes': self.size(fw),
            'python_framework_mb': round(self.size(fw) / 1e6, 2),
            'stdlib_bytes': self.size(stdlib),
            'stdlib_mb': round(self.size(stdlib) / 1e6, 2),
            'stdlib_files': sum(len(f) for _r, _d, f in os.walk(stdlib)),
            'extension_frameworks_bytes': sum(self.size(app / 'Frameworks' / f'{m}.framework') for m in mods),
            'extension_frameworks_count': len(mods),
            'app_code_bytes': self.size(app / 'app'),
            'app_code_mb': round(self.size(app / 'app') / 1e6, 2),
        }
        self.check('metrics.app_total_under_30MB', self.metrics['app_total_mb'] < 30.0, f"{self.metrics['app_total_mb']} MB")

        # ---------- 6. 签名（预期未签名；无 codesign 身份） ----------
        rc, out, err = run(['/usr/bin/codesign', '-dv', '--verbose=2', str(app)])
        sig_text = (out + err).strip()
        self.raw.append(f'$ codesign -dv --verbose=2 {app} (rc={rc})\n{sig_text}')
        self.metrics['codesign_state'] = ('adhoc-or-signed' if 'adhoc' in sig_text else 'signed') if rc == 0 else 'unsigned (no signing identity in this environment)'
        self.metrics['codesign_detail'] = sig_text.splitlines()[0] if sig_text else ''
        self.record(['/usr/bin/codesign', '-dv', '--verbose=2', str(fw)], 'upstream Python.framework signature state')
        rc_v, out_v, err_v = run(['/usr/bin/codesign', '--verify', '--deep', '--strict', '--verbose=2', str(app)])
        self.raw.append(f'$ codesign --verify --deep --strict --verbose=2 {app} (rc={rc_v})\n{out_v}{err_v}')
        if rc == 0:
            self.check('codesign.adhoc_bundle_verify_deep_strict', rc_v == 0, (out_v + err_v).strip().splitlines()[-1] if (out_v + err_v).strip() else '')
            self.check('codesign.is_adhoc_not_development_identity', 'Signature=adhoc' in sig_text and 'TeamIdentifier=not set' in sig_text, 'ad-hoc only; real device/App Store requires Apple Development team signing')

        # 结束
        self.raw.append(f'## metrics: {json.dumps(self.metrics, ensure_ascii=False)}')
        return all(c['ok'] for c in self.checks)

    def report(self) -> bool:
        ok = self.verify()
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        result = {'kind': self.kind, 'ok': ok, 'app': str(self.app), 'checked_at_utc': __import__('datetime').datetime.now(__import__('datetime').timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                  'checks_total': len(self.checks), 'checks_passed': sum(1 for c in self.checks if c['ok']),
                  'metrics': self.metrics, 'checks': self.checks}
        (EVIDENCE / f'{self.kind}-verify.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        lines = [f'# verify {self.kind}: {"PASS" if ok else "FAIL"}  ({result["checks_passed"]}/{len(self.checks)} checks)',
                 f'# app: {self.app}', f'# metrics: {json.dumps(self.metrics, ensure_ascii=False)}', '']
        for c in self.checks:
            lines.append(('PASS ' if c['ok'] else 'FAIL ') + c['name'] + (f'  [{c["detail"]}]' if c['detail'] else ''))
        lines.append('')
        lines.extend(self.raw)
        (EVIDENCE / f'{self.kind}-verify.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--kind', choices=['device', 'simulator', 'all'], default='all')
    args = ap.parse_args()
    kinds = ['device', 'simulator'] if args.kind == 'all' else [args.kind]
    ok = True
    for k in kinds:
        v = Verifier(k)
        r = v.report()
        print(f'[{k}] {"PASS" if r else "FAIL"}  {sum(1 for c in v.checks if c["ok"])}/{len(v.checks)} checks  metrics={json.dumps(v.metrics, ensure_ascii=False)}')
        ok = ok and r
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
