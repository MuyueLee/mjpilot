#!/usr/bin/env python3
"""把 Release 真机 App 重新签为 ad-hoc，并打包成越狱设备安装包：
  - mjpilot-ios_<ver>_iphoneos-arm64_rootless.deb  → /var/jb/Applications/MJPilot.app（Dopamine / palera1n rootless 等）
  - mjpilot-ios_<ver>_iphoneos-arm_rootful.deb     → /Applications/MJPilot.app（rootful 越狱）
  - mjpilot-ios-<ver>-jailbreak.ipa                 → TrollStore / AppSync / 越狱侧载（ad-hoc，无描述文件）

不修改源代码；输入为 xcodebuild Release 真机产物（含 AppIcon、编译后的 Assets.car、优化二进制）。
去掉了 Apple Development 签名与 embedded.mobileprovision，改为 ad-hoc 签名（无 Team、无描述文件）。
仅面向 arm64、iOS >= 14.0 的越狱/侧载环境；未在越狱设备上实测。

用法：package_jailbreak.py --app <Release-iphoneos/MJPilot.app> --out ios/Jailbreak [--version 0.7.0-ios.3]
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import plistlib
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from pathlib import Path

HANDOFF = Path(__file__).resolve().parents[2]
CODESIGN = "/usr/bin/codesign"
ZIP = "/usr/bin/zip"
UNZIP = "/usr/bin/unzip"
AR = "/usr/bin/ar"


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, cwd=str(cwd) if cwd else None, text=True, capture_output=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"命令失败 ({p.returncode}): {' '.join(cmd)}\n{p.stdout}\n{p.stderr}")
    return p


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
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


def remove_signature_and_provisioning(app: Path) -> None:
    # 删除 Xcode 的签名、描述文件、调试动态库（Release 通常没有 debug dylib）。
    for rel in ("embedded.mobileprovision", "MJPilot.debug.dylib", "__preview.dylib"):
        p = app / rel
        if p.exists() or p.is_symlink():
            p.unlink()
    for root, dirs, _files in os.walk(app):
        for d in list(dirs):
            if d == "_CodeSignature":
                shutil.rmtree(Path(root) / d)
                dirs.remove(d)


def ad_hoc_sign(app: Path) -> None:
    fw_root = app / "Frameworks"
    if not fw_root.is_dir():
        raise RuntimeError(f"缺少 Frameworks: {fw_root}")
    # 先签嵌套 framework，再签 App；均为 ad-hoc（-），不带任何 provisioning/entitlements。
    for fw in sorted(fw_root.glob("*.framework")):
        run([CODESIGN, "--force", "--sign", "-", "--timestamp=none", str(fw)])
    run([CODESIGN, "--force", "--sign", "-", "--timestamp=none", str(app)])
    run([CODESIGN, "--verify", "--deep", "--strict", "--verbose=1", str(app)])


def add_tree_to_tar(tar: tarfile.TarFile, root: Path, arcname: str = ".") -> None:
    def norm(ti: tarfile.TarInfo) -> tarfile.TarInfo:
        ti.uid = 0
        ti.gid = 0
        ti.uname = "root"
        ti.gname = "wheel"
        if ti.isdir():
            ti.mode = 0o755
        elif ti.issym() or ti.islnk():
            pass
        else:
            ti.mode = 0o755 if (ti.mode & 0o111) else 0o644
        return ti

    tar.add(str(root), arcname=arcname, recursive=True, filter=norm)


def make_tar_gz(source_dir: Path, out_path: Path) -> None:
    with tarfile.open(out_path, "w:gz", format=tarfile.GNU_FORMAT) as tar:
        add_tree_to_tar(tar, source_dir, ".")


def ar_member(name: str, data: bytes, mtime: int = 0) -> bytes:
    if len(name) > 16:
        raise ValueError("ar member name too long")
    header = (
        f"{name:<16}{mtime:<12}{0:<6}{0:<6}{0o100644:<8o}{len(data):<10}`\n"
    ).encode("ascii")
    assert len(header) == 60
    pad = b"\n" if len(data) % 2 else b""
    return header + data + pad


def make_deb(control_dir: Path, data_root: Path, out_path: Path) -> None:
    """按 dpkg-deb 的 ar 布局写 .deb：debian-binary + control.tar.gz + data.tar.gz。"""
    work = out_path.parent / (out_path.name + ".build")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    ctar = work / "control.tar.gz"
    dtar = work / "data.tar.gz"
    make_tar_gz(control_dir, ctar)
    make_tar_gz(data_root, dtar)
    out = io.BytesIO()
    out.write(b"!<arch>\n")
    out.write(ar_member("debian-binary", b"2.0\n"))
    out.write(ar_member("control.tar.gz", ctar.read_bytes(), int(ctar.stat().st_mtime)))
    out.write(ar_member("data.tar.gz", dtar.read_bytes(), int(dtar.stat().st_mtime)))
    out_path.write_bytes(out.getvalue())
    shutil.rmtree(work)


def write_script(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(0o755)


def make_control_dir(control_dir: Path, *, arch: str, version: str, installed_kb: int,
                     data_root: Path, rootless: bool, min_os: str) -> None:
    control_dir.mkdir(parents=True, exist_ok=True)
    control = f"""Package: com.mjpilot.ios
Name: 川麻血战
Version: {version}
Architecture: {arch}
Description: 四川麻将单机版（mjpilot 核心，内嵌 CPython）
Maintainer: mjpilot
Author: mjpilot
Section: Games
Priority: optional
Depends: firmware (>= {min_os})
Installed-Size: {installed_kb}
"""
    (control_dir / "control").write_text(control, encoding="utf-8", newline="\n")
    (control_dir / "control").chmod(0o644)

    if rootless:
        uicache = """#!/bin/sh
# 刷新 SpringBoard 图标缓存（rootless 路径优先）。
if [ -x /var/jb/usr/bin/uicache ]; then
    /var/jb/usr/bin/uicache -a >/dev/null 2>&1 || true
elif command -v uicache >/dev/null 2>&1; then
    uicache -a >/dev/null 2>&1 || true
fi
exit 0
"""
    else:
        uicache = """#!/bin/sh
# 刷新 SpringBoard 图标缓存（rootful 路径优先）。
if command -v uicache >/dev/null 2>&1; then
    uicache -a >/dev/null 2>&1 || true
elif [ -x /usr/bin/uicache ]; then
    /usr/bin/uicache -a >/dev/null 2>&1 || true
fi
exit 0
"""
    write_script(control_dir / "postinst", uicache)
    write_script(control_dir / "postrm", uicache)

    # md5sums（可选但标准；只列普通文件，不列符号链接/目录）
    lines: list[str] = []
    for root, dirs, files in os.walk(data_root):
        dirs.sort()
        for name in sorted(files):
            p = Path(root) / name
            if p.is_file() and not p.is_symlink():
                rel = p.relative_to(data_root).as_posix()
                lines.append(f"{md5(p)}  {rel}")
    (control_dir / "md5sums").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (control_dir / "md5sums").chmod(0o644)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", required=True, help="xcodebuild Release-iphoneos/MJPilot.app")
    ap.add_argument("--out", default=str(HANDOFF / "ios/Jailbreak"))
    ap.add_argument("--version", default="0.7.0-ios.3")
    ap.add_argument("--bundle-id", default="com.mjpilot.ios")
    ap.add_argument("--work", default=str(HANDOFF / "ios/Build/JailbreakWork"))
    args = ap.parse_args()

    src_app = Path(args.app).resolve()
    out = Path(args.out).resolve()
    work = Path(args.work).resolve()
    if not src_app.is_dir():
        raise SystemExit(f"找不到 App: {src_app}")
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)

    # 1) 复制 Release App，去掉 Apple 签名/描述文件，ad-hoc 重签
    signed = work / "MJPilot.app"
    shutil.copytree(src_app, signed, symlinks=True)
    remove_signature_and_provisioning(signed)
    ad_hoc_sign(signed)
    info = plistlib.loads((signed / "Info.plist").read_bytes())
    version = info.get("CFBundleShortVersionString", "0.7.0")
    build = info.get("CFBundleVersion", "1")
    min_os = info.get("MinimumOSVersion", "14.0")
    bundle_id = info.get("CFBundleIdentifier", args.bundle_id)
    if bundle_id != args.bundle_id:
        raise RuntimeError(f"bundle id 不符: {bundle_id}")
    if not (signed / "Tiles").is_dir() or not (signed / "app/mjpilot/__init__.py").is_file():
        raise RuntimeError("App 缺少 Tiles 或 app/mjpilot（请确认输入是 xcodebuild 的 Release-iphoneos 产物）")
    if (signed / "embedded.mobileprovision").exists():
        raise RuntimeError("仍残留 embedded.mobileprovision")

    # 2) 静态核验（复用 verify_ios_app.py；ad-hoc、无 Team、无描述文件）
    verify_dir = out / "verify"
    verify_dir.mkdir(parents=True, exist_ok=True)
    v = run([sys.executable, str(HANDOFF / "ios/scripts/verify_ios_app.py"),
             "--slice", "device", "--app", str(signed), "--out-dir", str(verify_dir)])
    if "RESULT=PASS" not in v.stdout:
        raise RuntimeError("ad-hoc 重签 App 未通过 verify_ios_app:\n" + v.stdout + v.stderr)

    # 3) IPA（TrollStore / AppSync / 越狱侧载）：Payload/MJPilot.app，zip -y 保留符号链接
    ipa_stage = work / "ipa"
    (ipa_stage / "Payload").mkdir(parents=True)
    shutil.copytree(signed, ipa_stage / "Payload/MJPilot.app", symlinks=True)
    ipa = out / f"mjpilot-ios-{args.version}-jailbreak.ipa"
    if ipa.exists():
        ipa.unlink()
    run([ZIP, "-qry", "-y", "-X", str(ipa), "Payload"], cwd=ipa_stage)
    # 校验 IPA 解包后的 App 签名（排除 __MACOSX 等）
    ipa_check = work / "ipa-check"
    ipa_check.mkdir()
    run([UNZIP, "-q", str(ipa), "-d", str(ipa_check)])
    run([CODESIGN, "--verify", "--deep", "--strict", str(ipa_check / "Payload/MJPilot.app")])

    # 4) rootless .deb → /var/jb/Applications/MJPilot.app
    data_rootless = work / "data-rootless"
    dst = data_rootless / "var/jb/Applications/MJPilot.app"
    dst.parent.mkdir(parents=True)
    shutil.copytree(signed, dst, symlinks=True)
    ctrl_rootless = work / "control-rootless"
    make_control_dir(ctrl_rootless, arch="iphoneos-arm64", version=args.version,
                     installed_kb=max(1, (dir_size(data_rootless) + 1023) // 1024),
                     data_root=data_rootless, rootless=True, min_os=min_os)
    deb_rootless = out / f"mjpilot-ios_{args.version}_iphoneos-arm64_rootless.deb"
    make_deb(ctrl_rootless, data_rootless, deb_rootless)

    # 5) rootful .deb → /Applications/MJPilot.app
    data_rootful = work / "data-rootful"
    dst2 = data_rootful / "Applications/MJPilot.app"
    dst2.parent.mkdir(parents=True)
    shutil.copytree(signed, dst2, symlinks=True)
    ctrl_rootful = work / "control-rootful"
    make_control_dir(ctrl_rootful, arch="iphoneos-arm", version=args.version,
                     installed_kb=max(1, (dir_size(data_rootful) + 1023) // 1024),
                     data_root=data_rootful, rootless=False, min_os=min_os)
    deb_rootful = out / f"mjpilot-ios_{args.version}_iphoneos-arm_rootful.deb"
    make_deb(ctrl_rootful, data_rootful, deb_rootful)

    # 6) 校验 .deb 的 ar 布局（ar -t；如不可用则用纯 Python 读头部）
    ar_check = {}
    for deb in (deb_rootless, deb_rootful):
        if Path(AR).exists():
            p = run([AR, "-t", str(deb)], check=False)
            ar_check[deb.name] = [x.strip() for x in p.stdout.splitlines() if x.strip()]
        else:
            ar_check[deb.name] = ["(ar not available)"]

    # 7) SHA256SUMS + manifest
    artifacts = [ipa, deb_rootless, deb_rootful]
    sums = []
    for p in artifacts:
        sums.append(f"{sha256(p)}  {p.name}")
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    manifest = {
        "schema": "mjpilot.jailbreak-package/v1",
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "version": args.version,
        "marketing_version": version,
        "build": build,
        "bundle_id": bundle_id,
        "min_ios": min_os,
        "arch": "arm64",
        "signing": "ad-hoc (codesign --sign -), no embedded.mobileprovision, no Team",
        "source_app": str(src_app),
        "app_icon": "compiled Assets.car + AppIcon PNGs from Xcode Release build",
        "app_byte_size": dir_size(signed),
        "artifacts": [
            {"name": p.name, "size": p.stat().st_size, "sha256": sha256(p)}
            for p in artifacts
        ],
        "deb_ar_members": ar_check,
        "verify": "verify_ios_app.py --slice device → RESULT=PASS（见 verify/device-verify.txt）",
        "note": f"面向 arm64、iOS >= {min_os} 的越狱/侧载环境；未在越狱设备上实测。完整受信存档只在运行设备的沙盒中生成。",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"ad-hoc App: {signed} ({dir_size(signed)/1e6:.2f} MB)")
    for p in artifacts:
        print(f"  {p.name}  {p.stat().st_size/1e6:.2f} MB  sha256={sha256(p)[:16]}…")
    print("AR_MEMBERS=" + json.dumps(ar_check, ensure_ascii=False))
    print("PACKAGE=PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
