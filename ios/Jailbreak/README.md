# 川麻血战（mjpilot）越狱 / 侧载安装包 — 0.7.0-ios.3

> 版本：`0.7.0-ios.3`（营销版本 `0.7.0`，build `2`，bundle id `com.mjpilot.ios`）
> 生成时间：2026-12-26（GitHub Actions，v0.7.0-ios.3）
> 来源：GitHub Actions（macos-15 + Xcode 16.4）**Release-iphoneos** 构建（优化二进制 + 编译后的 `Assets.car` + AppIcon），移除 Apple Development 签名与 `embedded.mobileprovision`，改用 **ad-hoc 签名**（`codesign --sign -`，无 Team、无描述文件）。
> 平台：**arm64（arm64e 设备可运行），最低 iOS 14.0**。
> 状态：**打包/格式/签名/载荷已校验；尚未在越狱设备上实机安装验证**（本机没有越狱设备）。
> 本目录为 `.3` 发布说明；安装包二进制见 GitHub Release `v0.7.0-ios.3`。

## 1. 文件选择

| 文件 | 适用环境 | 安装位置 | 架构 |
|---|---|---|---|
| `mjpilot-ios_0.7.0-ios.3_iphoneos-arm64_rootless.deb` | **rootless 越狱**（Dopamine、palera1n rootless、XinaA15 等） | `/var/jb/Applications/MJPilot.app` | `iphoneos-arm64` |
| `mjpilot-ios_0.7.0-ios.3_iphoneos-arm_rootful.deb` | **rootful 越狱**（palera1n rootful 等） | `/Applications/MJPilot.app` | `iphoneos-arm` |
| `mjpilot-ios-0.7.0-ios.3-jailbreak.ipa` | **TrollStore**、AppSync Unified / Filza 等越狱侧载 | 由安装器放入 `/Applications` 或容器 | ad-hoc IPA |

> 普通未越狱 iPhone **不能**安装这些包（没有 Apple 签名/描述文件，不能直接装；普通真机请用 Xcode/Personal Team 签名，见 [DEVICE-VERIFICATION.md](../../docs/ios/DEVICE-VERIFICATION.md)）。

### 重要兼容性

- **最低 iOS 14.0**：App 的 `MinimumOSVersion=14.0`（`.3` 已替换 iOS 15+/16+ SwiftUI API，最低 iOS 14.0）。**iOS 15.x 或更低的越狱机安装会失败/无法启动**。
- 只支持 **arm64**；不支持 32 位 armv7 老设备。
- 如果你的越狱机是 iOS 15 或更低，请告诉我 **具体 iOS 版本 + 越狱工具（rootless/rootful）**；需要单独评估把部署目标降到 iOS 15（替换 `SpatialTapGesture`、调整可用性），且本机没有旧系统 runtime，无法做旧系统实机回归，只能作为实验包。

## 2. 安装方法

### A. rootless `.deb`（Sileo / Zebra / 命令行）

1. 把 `mjpilot-ios_0.7.0-ios.3_iphoneos-arm64_rootless.deb` 传到越狱设备（AirDrop 到 Filza、SCP、或 Sileo 的本地文件源）。
2. 用 **Sileo / Zebra** 打开 `.deb` → Install / 确认；或在越狱终端（root）：
   ```sh
   dpkg -i /path/to/mjpilot-ios_0.7.0-ios.3_iphoneos-arm64_rootless.deb
   ```
   （rootless 环境使用 `/var/jb/usr/bin/dpkg`；Sileo 会自动调用。）
3. 安装后脚本会尝试 `/var/jb/usr/bin/uicache -a`；若桌面未出现图标，手动执行：
   ```sh
   /var/jb/usr/bin/uicache -a
   ```
4. 桌面出现 **川麻血战**，点击启动；首次启动会自动跑 53/53 契约自检（首页底部显示）。

### B. rootful `.deb`（Cydia / Sileo / Zebra / 命令行）

1. 传 `mjpilot-ios_0.7.0-ios.3_iphoneos-arm_rootful.deb` 到设备。
2. 用包管理器安装，或越狱终端（root）：
   ```sh
   dpkg -i /path/to/mjpilot-ios_0.7.0-ios.3_iphoneos-arm_rootful.deb
   uicache -a
   ```
3. 桌面出现 **川麻血战**。

### C. `.ipa`（TrollStore / AppSync）

- **TrollStore**：把 `mjpilot-ios-0.7.0-ios.3-jailbreak.ipa` AirDrop/存到 Files → 用 TrollStore 打开 → Install。仅限 TrollStore 支持的 iOS 版本（TrollStore 2 通常到 iOS 17.0，具体以你的设备为准）。
- **AppSync Unified + Filza**：用 Filza 点 IPA → Install；或 `appinst`（若已安装 AppSync）。
- IPA 内是 `Payload/MJPilot.app`，ad-hoc 签名、无 `embedded.mobileprovision`；**不能**用普通未越狱手机直接装。

## 3. 包内容与校验

- App：`MJPilot.app`，解包约 **20.93 MB / 628 个文件**；Xcode Release 优化二进制（arm64），含：
  - `MJPilot` 主程序（约 1.68 MB，已裁剪）；
  - `Frameworks/Python.framework` + 12 个扩展框架（`_bisect,_bz2,_datetime,_json,_lzma,_opcode,_random,_sha2,_sqlite3,_uuid,math,zlib`）；
  - `python/lib/python3.12` 公共 stdlib + `app/mjpilot` 核心（与交接包核心逐字节一致）；
  - `Tiles/` 28 张牌面；`Assets.car` + `AppIcon60x60@2x.png`；
  - 无 `MJPilot.debug.dylib`、无 `__preview.dylib`、无 `embedded.mobileprovision`；`_CodeSignature` 是 ad-hoc 签名资源。
- 签名：`codesign -dv` → `Signature=adhoc`、`TeamIdentifier=not set`、`Identifier=com.mjpilot.ios`；`codesign --verify --deep --strict` 通过（IPA 解包后、两个 `.deb` 解包后都验过）。
- 静态核验：`verify/device-verify.txt` → **`RESULT=PASS`（36/36）**（arm64 Mach-O、依赖/符号、12 扩展框架、stdlib、核心哈希、Info.plist、ad-hoc 等）。
- `.deb` 结构：`ar` 成员 `debian-binary`（`2.0\n`）+ `control.tar.gz` + `data.tar.gz`；`control` 含 `Package/Name/Version: 0.7.0-ios.3/Architecture/Depends: firmware (>= 14.0)/Installed-Size: 20437`；`postinst`/`postrm` 刷新 uicache；`md5sums` 628 项全部核对通过。
- `SHA256SUMS`（也见 `manifest.json`）：

```text
9b9d82f239446f7ad7b15650d9b5fe50d62df380478957a95e5601838115deab  mjpilot-ios-0.7.0-ios.3-jailbreak.ipa
c1a6eb83d5162a4fb2edf2915a9b508d41eafdd9ea87bc9c5e49324c7cf81a8a  mjpilot-ios_0.7.0-ios.3_iphoneos-arm64_rootless.deb
9a7a7337f8c437b647250e0001425970ae46fc0993905855702c99069f53cd9e  mjpilot-ios_0.7.0-ios.3_iphoneos-arm_rootful.deb
```

- 原始校验记录：`docs/ios/evidence/ios-release-0.7.0-ios.3/jailbreak-validation.txt`、`jailbreak-package.log`、`jailbreak-device-verify.txt`。

## 4. 已验证 / 未验证

**已验证（本机 macOS）**：

- Xcode Release 真机构建成功，优化二进制、AppIcon、扩展框架、stdlib 完整；`Info.plist` 为 `0.7.0 / 3 / 0.7.0-ios.3 / minOS 14.0`；
- ad-hoc 重签后 IPA 解包 / 两个 deb 解包均通过 `codesign --verify --deep --strict`；
- `verify_ios_app.py` 36/36 PASS；`.deb` 的 ar/control/data 布局、脚本权限、`md5sums` 全部校验；IPA/rootless/rootful 的 App 二进制一致。

**未验证（需要你的越狱设备）**：

- Sileo/Zebra/TrollStore/AppSync 实际安装与首次启动；
- 越狱环境（rootless 的 `/var/jb` 布局、rootful 的 `/Applications`、amfid/AppSync 策略）是否接受 ad-hoc 签名；
- 安装后真实对局、沙盒存档与恢复（逻辑与已通过真机/模拟器验证的同一 Release 代码一致，但该打包产物未实机跑过）。

如果安装器报错、图标不出现或启动闪退，请把 **越狱工具+版本、iOS 版本、报错文本/截图** 发我；常见处理：手动 `uicache -a`、确认选对 rootless/rootful 包、用 TrollStore/AppSync 换 IPA，或改用 `ldid` 重签。

## 5. 重新打包

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
# 干净工作区先准备 Build/ 与 .toolchain（若尚未执行）
bash ios/scripts/bootstrap.sh
# 1) Release 真机构建（含 AppIcon；可用 Personal Team 签名，打包脚本会重新 ad-hoc 签）
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Release \
  -destination 'generic/platform=iOS' -derivedDataPath "$PWD/ios/Build/DerivedData" \
  DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates build
# 2) ad-hoc 重签 + 生成 IPA / rootless deb / rootful deb / SHA256SUMS / manifest
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/package_jailbreak.py \
  --app "$PWD/ios/Build/DerivedData/Build/Products/Release-iphoneos/MJPilot.app" \
  --out "$PWD/ios/Jailbreak" --version 0.7.0-ios.3
```

脚本：`ios/scripts/package_jailbreak.py`；`.2` 构建日志：`docs/ios/evidence/ios-release-0.7.0-ios.3/xcodebuild-device-release.log`。
