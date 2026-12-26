#!/usr/bin/env python3
"""静态核验手工构建的 MJPilot.app（device / simulator）。

不依赖 xcodebuild/xcrun；直接调用 Xcode toolchain 的 otool/nm/codesign 与系统 file。
核验范围：Mach-O 平台/架构、Python.framework 链接与 rpath、_Py* 符号闭合、扩展框架与
.fwork/.origin 往返、资源布局（stdlib/app/vectors/Tiles）、核心源与交接包逐字节一致、
Info.plist、ad-hoc 签名。iOS 实际启动运行需真机/模拟器（本机不具备）。

用法：verify_ios_app.py --slice {device,simulator} --app <MJPilot.app> [--out-dir docs/ios/evidence/ios-app]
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

HANDOFF = Path(__file__).resolve().parents[2]
TOOLCHAIN = HANDOFF / ".toolchain"


def _developer_root() -> Path:
    """与 ios/spike/scripts/env.sh 同序解析：DEVELOPER → XCODE → xcode-select → 默认路径。"""
    dev = os.environ.get("DEVELOPER")
    if dev and (Path(dev) / "Toolchains/XcodeDefault.xctoolchain/usr/bin/otool").is_file():
        return Path(dev)
    xcode = os.environ.get("XCODE")
    if xcode:
        cand = Path(xcode) / "Contents/Developer"
        if (cand / "Toolchains/XcodeDefault.xctoolchain/usr/bin/otool").is_file():
            return cand
    try:
        out = subprocess.run(["xcode-select", "-p"], capture_output=True, text=True).stdout.strip()
    except OSError:
        out = ""
    if out and (Path(out) / "Toolchains/XcodeDefault.xctoolchain/usr/bin/otool").is_file():
        return Path(out)
    return Path("/Applications/Xcode.app/Contents/Developer")


XCODE = _developer_root()
TC = XCODE / "Toolchains/XcodeDefault.xctoolchain/usr/bin"
OTOOL = str(TC / "otool")
NM = str(TC / "nm")
CODESIGN = "/usr/bin/codesign"

DEFAULT_MODULES = [
    "_bisect", "_bz2", "_datetime", "_json", "_lzma", "_opcode", "_random",
    "_sha2", "_socket", "_sqlite3", "_ssl", "_uuid", "math", "zlib",
]
CORE_FILES = [
    "mjpilot/__init__.py", "mjpilot/bridge/session.py", "mjpilot/contract.py",
    "mjpilot/core/state.py", "mjpilot/core/hu.py", "mjpilot/core/score.py",
    "mjpilot/core/tiles.py", "mjpilot/core/rules.py", "mjpilot/agents/rule_ai.py",
    "mjpilot/agents/profiles.py", "mjpilot/store/profiles.py",
]

checks: list[dict] = []


def run(cmd: list[str]) -> tuple[int, str, str]:
    p = subprocess.run(cmd, text=True, capture_output=True)
    return p.returncode, p.stdout, p.stderr


def check(name: str, ok: bool, detail: str = "") -> bool:
    checks.append({"name": name, "ok": bool(ok), "detail": detail})
    return bool(ok)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slice", choices=["device", "simulator"], required=True)
    ap.add_argument("--app", required=True)
    ap.add_argument("--out-dir", default=str(HANDOFF / "docs/ios/evidence/ios-app"))
    args = ap.parse_args()
    app = Path(args.app).resolve()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    device = args.slice == "device"
    platform = "iphoneos" if device else "iphonesimulator"
    expected_platform_id = 2 if device else 7
    expected_fw_platform = "iPhoneOS" if device else "iPhoneSimulator"
    expected_minos = "14.0"

    exe = app / "MJPilot"
    if not check("app_dir_exists", app.is_dir() and exe.is_file(), str(app)):
        return finish(args, app, out_dir)

    # 1. Mach-O / LC_BUILD_VERSION
    _, fout, _ = run(["file", str(exe)])
    check("executable_is_arm64_macho", "Mach-O 64-bit executable arm64" in fout, fout.strip())
    _, lout, _ = run([OTOOL, "-l", str(exe)])
    m = re.search(r"cmd LC_BUILD_VERSION.*?platform (\d+).*?minos ([0-9.]+)", lout, re.S)
    if m:
        check("lc_build_version_platform", int(m.group(1)) == expected_platform_id, f"platform={m.group(1)} minos={m.group(2)}")
        check("lc_build_version_minos", m.group(2) == expected_minos, f"minos={m.group(2)} (expected {expected_minos})")
    else:
        check("lc_build_version_present", False, "LC_BUILD_VERSION not found")

    # 2. linked libraries + rpath
    _, libs, _ = run([OTOOL, "-L", str(exe)])
    # otool -L 对 fat/universal 可执行会为每个架构打印一行 "<path> (architecture ...):"；
    # 依赖行均以空白缩进，只取缩进行，避免把架构标题当依赖。
    lib_lines = [x.strip() for x in libs.splitlines() if x[:1] in (" ", "\t") and x.strip()]
    check("links_python_framework", bool(lib_lines) and lib_lines[0].startswith("@rpath/Python.framework/Python"),
          lib_lines[0] if lib_lines else "no dependencies")
    bad_libs = [x for x in lib_lines if not (x.startswith("@rpath/Python.framework/") or x.startswith("/System/Library/") or x.startswith("/usr/lib/"))]
    check("no_non_system_or_absolute_deps", not bad_libs, "; ".join(bad_libs) or "only system frameworks + @rpath Python")
    _, rpaths, _ = run([OTOOL, "-l", str(exe)])
    rp = re.findall(r"cmd LC_RPATH.*?path (.+?) \(offset", rpaths, re.S)
    check("rpath_executable_path_frameworks", any(x.strip() == "@executable_path/Frameworks" for x in rp), str([x.strip() for x in rp]))
    check("rpath_no_absolute_build_path", not any("/Users/" in x or "Xcode.app" in x for x in rp), str([x.strip() for x in rp]))

    # 3. Python.framework
    pyfw = app / "Frameworks/Python.framework"
    pybin = pyfw / "Python"
    check("python_framework_present", pybin.is_file(), str(pybin))
    _, pyfile, _ = run(["file", str(pybin)])
    check("python_framework_arm64", "arm64" in pyfile, pyfile.splitlines()[0] if pyfile else "")
    pyinfo = plistlib.loads((pyfw / "Info.plist").read_bytes())
    check("python_framework_bundle_id", pyinfo.get("CFBundleIdentifier") == "org.python.python", str(pyinfo.get("CFBundleIdentifier")))
    check("python_framework_version_3_12_10", pyinfo.get("CFBundleShortVersionString") == "3.12.10", str(pyinfo.get("CFBundleShortVersionString")))
    _, pyexport_out, _ = run([NM, "-gU", str(pybin)])
    py_exports = set()
    for line in pyexport_out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            py_exports.add(parts[-1])

    # 4. Undefined _Py* symbols resolved by bundled framework; mjpilot_embed symbols defined
    _, undef_out, _ = run([NM, "-u", str(exe)])
    undef = set()
    for line in undef_out.splitlines():
        parts = line.split()
        if parts:
            undef.add(parts[-1])
    py_undef = sorted(s for s in undef if s.startswith("_Py") or s.startswith("__Py"))
    missing = [s for s in py_undef if s not in py_exports]
    check("_Py_symbols_all_resolved_by_bundled_framework", bool(py_undef) and not missing,
          f"{len(py_undef)} undefined _Py* symbols; missing={missing[:5]}")
    _, defined_out, _ = run([NM, "-gU", str(exe)])
    defined = set()
    for line in defined_out.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[-2] in ("T", "t", "D", "d", "S", "s", "B", "b"):
            defined.add(parts[-1])
        elif len(parts) == 2 and parts[0] in ("T", "D", "S", "B"):
            defined.add(parts[1])
    embed_defs = sorted(s for s in defined if s.startswith("_mjpilot_embed_"))
    embed_undef = sorted(s for s in undef if s.startswith("_mjpilot_embed_"))
    check("embed_c_api_defined", len(embed_defs) >= 15 and not embed_undef,
          f"defined={len(embed_defs)} undefined={embed_undef}")

    # 5. extension frameworks + .fwork/.origin
    fw_root = app / "Frameworks"
    ext_fws = sorted(p for p in fw_root.glob("*.framework") if p.name != "Python.framework")
    check("extension_framework_count", len(ext_fws) == len(DEFAULT_MODULES), f"{len(ext_fws)} frameworks: {[p.name for p in ext_fws]}")
    dynload = app / "python/lib/python3.12/lib-dynload"
    ext_ok = True
    ext_details = []
    for mod in DEFAULT_MODULES:
        fw = fw_root / f"{mod}.framework"
        binary = fw / mod
        fwork = dynload / f"{mod}.cpython-312-{platform}.fwork"
        origin = fw / f"{mod}.origin"
        ok = binary.is_file() and fwork.is_file() and origin.is_file()
        if ok:
            _, bf, _ = run(["file", str(binary)])
            ok = "arm64" in bf and "dynamically linked shared library" in bf
            ok = ok and fwork.read_text().strip() == f"Frameworks/{mod}.framework/{mod}"
            ok = ok and origin.read_text().strip() == f"python/lib/python3.12/lib-dynload/{mod}.cpython-312-{platform}.fwork"
            ok = ok and os.access(binary, os.X_OK)
            inf = plistlib.loads((fw / "Info.plist").read_bytes())
            ok = ok and inf.get("CFBundleIdentifier") == f"com.mjpilot.ios.ext.{mod.replace('_', '-').lstrip('-')}"
            _, deps, _ = run([OTOOL, "-L", str(binary)])
            # otool -L 对 dylib 会先打印自身 LC_ID_DYLIB（Modules/<mod>.cpython-312-*.so），不是外部依赖。
            bad = [x.strip() for x in deps.splitlines() if x[:1] in (" ", "\t") and x.strip()
                   and not (x.strip().startswith("@rpath/Python.framework/")
                            or x.strip().startswith("/System/Library/")
                            or x.strip().startswith("/usr/lib/")
                            or re.match(r"^Modules/.*\.so ", x.strip()))]
            ok = ok and not bad
        if not ok:
            ext_ok = False
            ext_details.append(mod)
    check("extension_frameworks_and_fwork_origin_consistent", ext_ok, "failed: " + ",".join(ext_details) if ext_details else f"{len(DEFAULT_MODULES)}/{len(DEFAULT_MODULES)}")
    leftovers = sorted(str(p.relative_to(app)) for p in dynload.rglob("*.so"))
    check("no_raw_so_left_in_dynload", not leftovers, str(leftovers[:5]))
    pycache = sorted(str(p.relative_to(app)) for p in app.rglob("__pycache__"))
    pyc = sorted(str(p.relative_to(app)) for p in app.rglob("*.pyc"))
    check("no_pycache_or_pyc", not pycache and not pyc, f"pycache={len(pycache)} pyc={len(pyc)}")

    # 6. stdlib + app resources
    stdlib = app / "python/lib/python3.12"
    check("stdlib_present_os_json_encodings", all((stdlib / p).exists() for p in ["os.py", "json/__init__.py", "encodings/__init__.py", "pathlib.py"]), str(stdlib))
    check("stdlib_no_test_tkinter", not any((stdlib / p).exists() for p in ["test", "tkinter", "idlelib", "unittest"]), "trimmed non-runtime dirs absent")
    app_code = app / "app"
    check("app_mjpilot_package", (app_code / "mjpilot/__init__.py").is_file() and (app_code / "mjpilot/bridge/session.py").is_file(), str(app_code))
    check("embed_dispatch_present", (app_code / "mjpilot_embed_runtime.py").is_file(), str(app_code / "mjpilot_embed_runtime.py"))
    vec = app_code / "mjpilot/vectors"
    vec_files = sorted(str(p.relative_to(vec)) for p in vec.rglob("*.json") if p.name != "schema.json") if vec.is_dir() else []
    check("vectors_53_bundled", len(vec_files) == 53, f"{len(vec_files)} vector JSON files")
    tiles = sorted(p.name for p in (app / "Tiles").glob("*.png"))
    check("tiles_28_bundled", len(tiles) == 28 and "tile_back.png" in tiles, f"{len(tiles)} PNGs")
    # 核心源与交接包逐字节一致（证明 App 内是原样核心，非 Swift 重写）
    mismatches = []
    for rel in CORE_FILES + ["tests/vectors/schema.json"]:
        src = HANDOFF / rel
        dst = app_code / "mjpilot" / rel if rel.startswith("mjpilot/") else app_code / "mjpilot" / rel
        # mjpilot 包内相对路径：<app>/app/mjpilot/...；vectors 在 <app>/app/mjpilot/vectors/...
        if rel.startswith("mjpilot/"):
            dst = app_code / rel
        else:
            dst = app_code / "mjpilot/vectors" / Path(rel).name
        if not dst.is_file() or sha256(dst) != sha256(src):
            mismatches.append(rel)
    check("core_sources_identical_to_handoff", not mismatches, f"{len(CORE_FILES)} core files + vector schema byte-identical" if not mismatches else str(mismatches))

    # 7. Info.plist
    info = plistlib.loads((app / "Info.plist").read_bytes())
    check("plist_executable_MJPilot", info.get("CFBundleExecutable") == "MJPilot", str(info.get("CFBundleExecutable")))
    check("plist_bundle_id", info.get("CFBundleIdentifier") == "com.mjpilot.ios", str(info.get("CFBundleIdentifier")))
    check("plist_versions", info.get("CFBundleShortVersionString") == "0.7.0" and info.get("CFBundleVersion") == "4", f"{info.get('CFBundleShortVersionString')} ({info.get('CFBundleVersion')})")
    check("plist_build_label", info.get("MJPilotBuildLabel") == "0.7.0-ios.4", str(info.get("MJPilotBuildLabel")))
    check("plist_min_os_14", info.get("MinimumOSVersion") == "14.0", str(info.get("MinimumOSVersion")))
    check("plist_supported_platform", info.get("CFBundleSupportedPlatforms") == [expected_fw_platform], str(info.get("CFBundleSupportedPlatforms")))
    check("plist_orientation_portrait", info.get("UISupportedInterfaceOrientations") == ["UIInterfaceOrientationPortrait"], str(info.get("UISupportedInterfaceOrientations")))
    check("plist_dark_ui", info.get("UIUserInterfaceStyle") == "Dark", str(info.get("UIUserInterfaceStyle")))

    # 8. Codesign
    rc, csout, cserr = run([CODESIGN, "--verify", "--deep", "--strict", "--verbose=1", str(app)])
    check("codesign_verify_deep_strict", rc == 0, (csout + cserr).strip().splitlines()[-1] if (csout + cserr).strip() else "ok")
    rc, dvout, dverr = run([CODESIGN, "-dv", str(app)])
    dv = dvout + dverr
    check("codesign_is_adhoc_only_not_distribution", "Signature=adhoc" in dv and "TeamIdentifier=not set" in dv,
          "ad-hoc; 真机/TestFlight/App Store 需用 Apple 证书重签全部嵌套 framework 与 App")

    # 9. size
    total = 0
    file_count = 0
    for root, _dirs, files in os.walk(app):
        for f in files:
            p = Path(root) / f
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
                file_count += 1
    check("bundle_file_count", file_count > 400, f"{file_count} files, {total / 1e6:.2f} MB")
    return finish(args, app, out_dir, file_count=file_count, total=total)


def finish(args, app: Path, out_dir: Path, file_count: int = 0, total: int = 0) -> int:
    ok = all(c["ok"] for c in checks)
    result = {
        "slice": args.slice,
        "app": str(app),
        "ok": ok,
        "passed": sum(1 for c in checks if c["ok"]),
        "failed": sum(1 for c in checks if not c["ok"]),
        "total": len(checks),
        "bundle_size_bytes": total,
        "bundle_files": file_count,
        "checks": checks,
        "note": "静态核验通过不代表已在 iOS 运行时启动；本机无 CoreSimulator runtime/签名身份/真机。",
    }
    (out_dir / f"{args.slice}-verify.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"MJPilot.app [{args.slice}] verify: passed={result['passed']} failed={result['failed']} total={result['total']} ok={ok}",
             f"app={app}", f"bundle={total / 1e6:.2f} MB / {file_count} files", ""]
    for c in checks:
        lines.append(("PASS " if c["ok"] else "FAIL ") + c["name"] + ("  — " + c["detail"] if c["detail"] else ""))
    lines.append("")
    lines.append("RESULT=" + ("PASS" if ok else "FAIL"))
    text = "\n".join(lines) + "\n"
    (out_dir / f"{args.slice}-verify.txt").write_text(text, encoding="utf-8")
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
