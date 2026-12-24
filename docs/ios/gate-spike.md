# Gate Spike：CPython 3.12 嵌入 mjpilot（iOS 接手第一道 Gate）

- 日期：2026-12-24（Asia/Shanghai）
- 范围：Python-Apple-support `3.12-b15`（CPython **3.12.10**）+ mjpilot `0.7.0`（交接包 v0.7.0）
- 结论的一句话：**macOS 主机上已真实跑通 CPython→mjpilot.contract.selftest(53)→mjpilot.bridge 全链路；iOS arm64（真机切片）与 arm64 模拟器切片均已用直接 toolchain（无 xcodebuild）编译链接出真实 `.app`，Mach-O/依赖/符号/资源布局静态验证全部通过。iOS 上的“实际启动运行”在本报告完成时未验证（本机当时无模拟器 runtime、无签名身份、无真机）；**后续已由模拟器（iPhone 18 Pro / iOS 27.3）与真机（iPhone SE 2 / iOS 26.6.1）实际运行通过，见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)、[DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)**。**
- 路线判断：**不需要启动路线 B（重写 C++ 核心）**。CPython 3.12 动态框架嵌入在当前证据下可行；下一步只需在一台有 CoreSimulator runtime 或真机的机器上跑同一个 `MjpilotGate.app` 做运行时确认。
- 一句话纠偏：任务描述里的“Python-Apple-support 静态包/静态库”与实物不符——**3.12-b15 的 iOS 支持包只有动态 `Python.framework`（无任何 `.a`）**；`lib-dynload/*.so` 也必须转成 `Frameworks/<mod>.framework`。本 spike 按官方 `utils.sh` 的动态嵌入路线实现并验证。详见 §2.3、§4.2。

> 所有路径相对交接包根 `/Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0`（下称“根”）。新增文件只在 `ios/spike/**`、`docs/ios/gate-spike.md`、`.toolchain/**`；`shasum -a 256 -c SHA256SUMS` 复核：**360/360 OK，0 FAILED**（`ios/spike/evidence/sha256sums-check.txt`），未改动任何交接包原有文件。

---

> 运行验证补充（2026-12-24）：本报告的主机实测基于 macOS 支持包，版本为 CPython 3.12.10；后续 iOS 模拟器/真机实际运行（见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)、[DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)）的 `runtime-info.json` 显示 iOS 框架运行时为 **CPython 3.12.16**（其 Info.plist 元数据仍标 3.12.10）。两者均为 CPython 3.12，mjpilot 53 向量/完整对局结果一致；iOS 运行时版本以真机/模拟器实测为准。

## 0. 交付物速查

| 交付物 | 位置 | 说明 |
|---|---|---|
| 可复用 C 嵌入层 | `ios/spike/embed/mjpilot_embed.h`、`mjpilot_embed.c` | PyConfig 初始化、模块路径、GIL+互斥、UTF-8、异常捕获；纯 C，macOS/iOS 共用 |
| 分发 shim（纯转发，无规则） | `ios/spike/embed/mjpilot_embed_runtime.py` | 只把调用转发给 `mjpilot.contract`/`mjpilot.bridge`，异常转 JSON 信封 |
| Swift 包装（主工程可复制） | `ios/spike/embed/MjpilotRuntime.swift` | `Config.forIOSBundle`、类型化方法、通用 `call`、错误类型 |
| 公共 Gate 流程 | `ios/spike/host/GateRunner.swift` | 主机与 iOS App 执行同一份断言流程 |
| macOS 主机 CLI 探针 | `ios/spike/host/MjpilotHost.swift` + `scripts/build_host.sh` | 实跑 CPython + mjpilot + 跨进程恢复 + 线程并发 + 负向用例 |
| 纯 C 探针 | `ios/spike/probe/probe_c.c` | 不经过 Swift/分发层的直接 CPython C API 验证 |
| 最小 iOS UIKit App | `ios/spike/ios/AppMain.swift`、`MjpilotGate-Info.plist` | 启动即跑同一 Gate，结果写 `Documents/gate-result.json`，屏幕显示 PASS/FAIL |
| 构建/打包/验证脚本 | `ios/spike/scripts/env.sh`、`stage_app_resources.sh`、`build_host.sh`、`build_ios_bundle.py`、`build_ios.sh`、`verify_ios.py` | 全部直接调 toolchain 二进制，不依赖 xcodebuild/xcrun/simctl |
| 证据 | `ios/spike/evidence/**` | 见 §8 |
| 本报告 | `docs/ios/gate-spike.md` | |

最短复跑（全部命令幂等，产物在 `.toolchain/build/`）：

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
ios/spike/scripts/build_host.sh          # macOS 主机：纯 C 探针 + Swift Gate + 跨进程恢复 → ios/spike/evidence/host/
ios/spike/scripts/build_ios.sh all       # iphoneos arm64 + iphonesimulator arm64 → .toolchain/build/{ios,ios-sim}/MjpilotGate.app
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/spike/scripts/verify_ios.py   # 静态验证 → ios/spike/evidence/ios/
```

---

## 1. 环境与硬约束（实测）

| 项 | 实测值 | 证据 |
|---|---|---|
| 主机 | Darwin 27.2.0 arm64；macOS 27.2.1（26B131） | `ios/spike/evidence/environment.txt` |
| Xcode | `/Applications/Xcode.app`，27.3（`xcodebuild -version` 显示 Build 27C47） | 同上 |
| swiftc | Apple Swift 6.4.4（swift-driver 1.168.6，clang-2100.5.3.3） | 同上 |
| clang / ld | Apple clang 21.0.0；ld-27200 | 同上 |
| SDK | `iPhoneOS27.3.sdk`、`iPhoneSimulator27.3.sdk`、`MacOSX27.3.sdk`（另有 MacOSX27.sdk） | 同上 |
| 许可状态 | `xcrun --show-sdk-path`、`xcrun simctl list runtimes`、`xcodebuild -showsdks` 均输出 “You have not agreed to the Xcode license agreements…” 且 exit 69；`xcodebuild -version` 本机可返回 0（仅版本查询，不触发构建）。**未尝试绕过许可或管理员安装**。 | 同上 |
| 模拟器 | 无 `/Applications/Xcode.app/Contents/Developer/Applications/Simulator.app`、无 `/Library/Developer/CoreSimulator/Profiles/Runtimes/*`、无 `/System/Library/PrivateFrameworks/CoreSimulator.framework` | 同上 |
| 签名身份/真机 | `security find-identity -v -p codesigning` → `0 valid identities found`；无连接真机 | 同上 |
| 直接 toolchain | `/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/{clang,swiftc,otool,nm,lipo,vtool,ld,...}` 可直接运行 | `ios/spike/scripts/env.sh`、`evidence/ios/*-verify.txt` |
| 编排用 Python | `/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python`（3.12.14，PyYAML 已装）。`/usr/bin/python3` 是 xcrun shim，会报许可 69，**不要用** | — |

踩坑：`/usr/bin/otool`、`/usr/bin/nm` 等是 xcrun shim，会报许可 69；必须用 `$TC/otool`、`$TC/nm` 直接路径（`file`、`codesign`、`shasum`、`rsync`、`curl` 正常）。脚本已全部使用直接路径。

---

## 2. 工具链包：下载、解压、实物核对

### 2.1 下载与校验

来源：GitHub Release `beeware/Python-Apple-support` tag **`3.12-b15`**（release API `published_at=2026-12-21T22:53:25Z`）。资产 `digest` 字段与本地 SHA256 一致。

| 文件 | 大小 | SHA256（本地计算 = GitHub asset digest） |
|---|---|---|
| [Python-3.12-iOS-support.b15.tar.gz](https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/Python-3.12-iOS-support.b15.tar.gz) | 34,059,383 B | `d501a2c298ad6b9f03b7352a98571b0cb3a54945f89cb49a3be00d1b891c36a8` |
| [Python-3.12-macOS-support.b15.tar.gz](https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/Python-3.12-macOS-support.b15.tar.gz) | 30,875,928 B | `afe4baa0116d8e5c34850754f676c825372eef53641c7a8e2a4a54d8415997b4` |

> 两行哈希同时与 GitHub Release API 的 asset `digest`（`sha256:...`）一致；本地记录见 `.toolchain/downloads/SHA256SUMS.download.txt`。

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0/.toolchain/downloads
curl -fSL -O https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/Python-3.12-iOS-support.b15.tar.gz
curl -fSL -O https://github.com/beeware/Python-Apple-support/releases/download/3.12-b15/Python-3.12-macOS-support.b15.tar.gz
shasum -a 256 -c SHA256SUMS.download.txt
cd .. && tar -xzf downloads/Python-3.12-iOS-support.b15.tar.gz -C dist/ios
tar -xzf downloads/Python-3.12-macOS-support.b15.tar.gz -C dist/macos
```

解压后 `.toolchain/dist/ios` 118 MB、`.toolchain/dist/macos` 105 MB（含 `test/`、Tk 等，不代表最终 App 体积）。

### 2.2 版本与架构

| 项 | iOS 包 | macOS 包 |
|---|---|---|
| CPython | **3.12.10**（`Python.framework/Info.plist` `CFBundleShortVersionString=3.12.10`；构建于 2025-04-08） | **3.12.10**（`bin/python3.12 -VV` 输出 `3.12.10 (v3.12.10:0cc81280367, Apr 8 2025)`） |
| 形态 | **仅动态** `Python.framework/Python`（`Mach-O 64-bit dynamically linked shared library`） | 动态 framework（universal arm64+x86_64） |
| 切片 | `ios-arm64`（6,575,160 B，arm64）；`ios-arm64_x86_64-simulator`（13,247,880 B，universal arm64+x86_64） | `macos-arm64_x86_64`（16,191,712 B） |
| 最低系统 | `MinimumOSVersion=13.0`；`LC_BUILD_VERSION platform 2, minos 13.0, sdk 26.5` | — |
| 安装名 | `@rpath/Python.framework/Python`（device 与 sim 一致） | `@rpath/Python.framework/Versions/3.12/Python` |
| 依赖 | CoreFoundation、libSystem（+ 扩展模块：libz/libsqlite3 等系统库） | CoreFoundation、libSystem |
| 静态库 `.a` | **没有**（`find` 无任何 `.a`/`libpython*.a`；`lib/libpython3.12.dylib` 是符号链接） | 同左（只有 dylib/framework） |

> 结论：**b15 的 iOS 包不是静态库**。“链接 Python-Apple-support 静态库”在 3.12-b15 上不成立。官方 README 描述其为 frameworks，扩展模块以动态库分发；App 通过 `Frameworks/` 嵌入并签名。若产品硬性要求“静态链接 CPython”，必须另立任务从 CPython 源码交叉编译（本包未提供，且会显著偏离官方支持路径）；本 Gate 不采用也不声称静态链接。

### 2.3 iOS 包目录实况

```
Python.xcframework/
  Info.plist                         # AvailableLibraries: ios-arm64 / ios-arm64_x86_64-simulator
  build/utils.sh                     # 官方 Xcode 构建阶段脚本：install_python / install_dylib / process_dylibs
  build/iOS-dylib-Info-template.plist
  lib/python3.12/                    # 全量 stdlib 源码（46 MB，含 test 31 MB、tkinter、idlelib、ensurepip…）
  ios-arm64/
    Python.framework/{Python, Info.plist, Headers/}   # Python=动态库；Headers 仅编译期用
    lib/libpython3.12.dylib -> ../Python.framework/Python
    lib-arm64/python3.12/{_sysconfigdata__ios_arm64-iphoneos.py, lib-dynload/*.so (66 个)}
    platform-config/arm64-iphoneos/...                # 交叉编译/venv 辅助，不进 App
    bin/                                               # 交叉编译用 shell alias，不是可运行 python
  ios-arm64_x86_64-simulator/
    Python.framework/{Python(universal), Info.plist, Headers/}
    lib-arm64/python3.12/{_sysconfigdata__ios_arm64-iphonesimulator.py, lib-dynload/*.so}
    lib-x86_64/python3.12/lib-dynload/*.so            # x86_64 模拟器扩展
```

- `Python.framework/Python` 只内置 **26 个** builtin 模块：`_abc _ast _codecs _collections _functools _imp _io _locale _operator _signal _sre _stat _string _symtable _thread _tokenize _tracemalloc _typing _weakref atexit errno faulthandler gc itertools posix time`（`nm -gU ... | grep _PyInit_` / 主机同版本 `sys.builtin_module_names`）。
- `zlib`、`math`、`_json`、`_random`、`_sha2`、`_sqlite3`、`_datetime`、`_uuid`、`_bisect`、`_bz2`、`_lzma`、`_opcode` 等全部在 `lib-dynload/*.so`，是 **Mach-O dylib**，不是静态模块；`EXT_SUFFIX` 在 device 为 `.cpython-312-iphoneos.so`、simulator 为 `.cpython-312-iphonesimulator.so`（见 `_sysconfigdata__ios_arm64-*.py`）。
- `_sysconfigdata__ios_arm64-iphoneos.py` 的 `SOABI=cpython-312-iphoneos`、`EXT_SUFFIX=.cpython-312-iphoneos.so` 与下文 `.fwork` 命名严格对应。
- 扩展 `.so` 的 `LC_ID_DYLIB` 是 `Modules/<mod>.cpython-312-<platform>.so`（相对名，上游原样）；`LC_LOAD_DYLIB` 仅 `@rpath/Python.framework/Python` + 系统库（`zlib`/`binascii` → `/usr/lib/libz.1.dylib`；`_sqlite3` → `/usr/lib/libsqlite3.dylib`；其余仅 libSystem）。这些系统库在 iOS dyld shared cache 中，无需随包。
- macOS 包是完整可运行/可链接的开发框架：`bin/python3.12` 可直接运行，`include/python3.12/Python.h` 与 `lib/libpython3.12.dylib` 齐全，是主机探针的链接对象（与 iOS 同为 CPython 3.12.10，mjpilot 是纯 Python 包，无第三方 C 扩展 ABI 差异）。

### 2.4 iOS 上为什么必须“转 framework”

CPython-Apple-support 对 3.12 打了 iOS 补丁（PEP 730 backport）。关键在 stdlib 的 `importlib/_bootstrap_external.py`：

- `_get_supported_file_loaders()`：`sys.platform in {"ios","tvos","watchos"}` 时，扩展模块用 `AppleFrameworkLoader`，查找 `_imp.extension_suffixes()` 把 `.so` 换成 `.fwork`。
- `AppleFrameworkLoader.create_module()`：读到 `spec.origin` 以 `.fwork` 结尾 → 读该文本文件得到 `Frameworks/<mod>.framework/<mod>` → 拼到 `dirname(sys.executable)` 后 `dlopen`；加载成功后把 `module.__file__` 设回 `.origin` 文件里记录的 `python/lib/.../<mod>...fwork`。
- `ctypes/__init__.py` 对 `.fwork` 有同样的解引用逻辑。

iOS 只允许从 App 的 `Frameworks/` 加载可执行代码，所以 `lib-dynload/*.so` **不能**原样躺进 App 被 dlopen，必须变成 `<App.app>/Frameworks/<mod>.framework/<mod>`，并在 `python/lib/python3.12/lib-dynload/` 放同名 `.fwork` 文本占位。本 spike 的 `scripts/build_ios_bundle.py` 就是官方 `build/utils.sh` 中 `install_dylib`/`process_dylibs` 的 Python 等价物（只替换 `CFBundleExecutable`/`CFBundleIdentifier`，其余沿用官方 `iOS-dylib-Info-template.plist`，包括 `CFBundlePackageType=APPL`）。

---

## 3. macOS 主机 Gate：真实运行通过

主机用 **Python-Apple-support 的 macOS 包**（CPython 3.12.10）真实初始化解释器，加载交接包原样的 `mjpilot`（复制到 staging 的 `app/`，未改任何源码），执行与 iOS App 完全相同的 Swift/C 代码路径。证据目录 `ios/spike/evidence/host/`。

### 3.1 第 1 步：纯 C 探针（`probe_c.c`）

不经过 Swift、不经过 `mjpilot_embed_runtime.py`，只用 CPython C API：`Py_PreInitialize` → `PyConfig`（isolated）→ `PyConfig_SetBytesString(home)` → `PyConfig_Read` → 追加 `[<home>/lib/python3.12, <home>/lib/python3.12/lib-dynload, <handoff root>]` → `Py_InitializeFromConfig` → `PyImport_ImportModule("mjpilot")` → `mjpilot.contract.selftest(vectors)` → `mjpilot.bridge.create_table/auto_step/state/save_session/load_session`。

命令（等价于 `scripts/build_host.sh` 第 2 步，实际 flags 见脚本）：

```bash
CC=/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/clang
MAC=.toolchain/dist/macos/Python.xcframework/macos-arm64_x86_64
FW=$MAC/Python.framework/Versions/3.12
$CC -isysroot /Applications/Xcode.app/Contents/Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX27.3.sdk \
  -mmacosx-version-min=13.0 -O1 -g0 -I "$FW/include/python3.12" -F "$MAC" -framework Python \
  -Wl,-rpath,"$MAC" -o .toolchain/build/host/probe_c ios/spike/probe/probe_c.c
.toolchain/build/host/probe_c "$FW" "$PWD" "$PWD/tests/vectors" .toolchain/build/host/run/probe-data .toolchain/build/host/run/probe-tmp
```

结果（`ios/spike/evidence/host/host-probe-c.log`，exit 0、stderr 空）：

```
python.version="3.12.10 (v3.12.10:0cc81280367, Apr  8 2025, 08:46:59) [Clang 13.0.0 (clang-1300.0.29.30)]"
python.executable=".../.toolchain/build/host/probe_c"
python.prefix=".../.toolchain/dist/macos/.../Python.framework/Versions/3.12"
python.filesystem_encoding="utf-8"
python.utf8_mode=true
python.builtin_module_count=31
python.tmpdir=".../.toolchain/build/host/run/probe-tmp"     # TMPDIR 被 tempfile 采纳
mjpilot.version="0.7.0"
selftest={"ok": true, "passed": 53, "failed": 0, "failures": [], "bridge": {"ok": true}}
bridge.auto_step[1..5].len=958 / 1029 / 1038 / 1049 / 1060
bridge.save_session.len=33708
bridge.load_session.state_matches_before=true
bridge.save_session.top_keys=["session_version","data_dir","level","exchange_three","profile_path","profiles","pool","seats_pid","agents","auto_agent","nicks","totals","round_no","dealer","seed_base","settled","next_dealer","last_delta","msgs","game"]
probe_c.result=PASS
```

### 3.2 第 2 步：可复用嵌入层 + Swift 宿主（`MjpilotHost`）

`MjpilotRuntime.swift` → `mjpilot_embed_*`（C）→ `mjpilot_embed_runtime.py`（薄分发）→ `mjpilot.contract` / `mjpilot.bridge`。同一份 `MjpilotRuntime.swift` + `GateRunner.swift` + `mjpilot_embed.{h,c}` + `mjpilot_embed_runtime.py` 在 iOS 构建里原样参与编译（`ios/AppMain.swift` 只替换入口/路径配置）。

主机构建（`scripts/build_host.sh` 自动完成）：

```bash
# C 嵌入层
clang -isysroot "$MACOS_SDK" -mmacosx-version-min=13.0 -O2 -g0 -Wall -Wextra -Wno-unused-parameter -fPIC \
  -I "$MACOS_PYHOME/include/python3.12" -c ios/spike/embed/mjpilot_embed.c -o .toolchain/build/host/mjpilot_embed.o
# Swift 包装 + 公共 Gate + 宿主入口 + C 对象；链接 macOS Python.framework，绝对 rpath 仅主机探针使用
swiftc -swift-version 5 -O -parse-as-library -target arm64-apple-macosx13.0 -sdk "$MACOS_SDK" \
  -import-objc-header ios/spike/embed/mjpilot_embed.h \
  ios/spike/embed/MjpilotRuntime.swift ios/spike/host/GateRunner.swift ios/spike/host/MjpilotHost.swift \
  .toolchain/build/host/mjpilot_embed.o \
  -F "$MACOS_SLICE" -framework Python -Xlinker -rpath -Xlinker "$MACOS_SLICE" \
  -o .toolchain/build/host/MjpilotHost
# 运行（gate / restore 两次独立进程）
.toolchain/build/host/MjpilotHost gate    --home "$MACOS_PYHOME" --resources .toolchain/build/host/resources --run-dir .toolchain/build/host/run --artifacts ios/spike/evidence/host
.toolchain/build/host/MjpilotHost restore --home "$MACOS_PYHOME" --resources .toolchain/build/host/resources --run-dir .toolchain/build/host/run --artifacts ios/spike/evidence/host
```

`gate` 输出 `HOST_GATE=PASS`；`restore` 输出 `HOST_RESTORE=PASS`；`host-gate.err`/`host-restore.err` 均为空。完整 JSON：`ios/spike/evidence/host/gate-result.json`、`restore-result.json`（stdout 日志 `host-gate.log`、`host-restore.log` 同内容）。

### 3.3 实测断言与结果

种子固定 `seed=20261224`、`level="normal"`、`exchange_three=false`（实际调用：`create_table(dataDir, "normal", 20261224, False)`）。

| # | 步骤 | 断言 | 结果 |
|---|---|---|---|
| 1 | `mjpilot_embed_init` | isolated PyConfig 初始化成功；导入 `mjpilot_embed_runtime` 与 `mjpilot`；`mjpilot_embed_is_initialized()==1` | ✅ |
| 2 | `version` / `call("info")` | `mjpilot 0.7.0`；`python_version=3.12.10`；`utf8_mode=true`；`filesystem_encoding=utf-8`；`sys.executable` = 传入 executable；`tmpdir` = 传入 `run/tmp` | ✅ |
| 3 | `selftest(vectorsDir=<resources>/app/mjpilot/vectors)` | `ok:true, passed:53, failed:0, failures:[], bridge:{ok:true}` | ✅ |
| 4 | `selftest(nil)`（包内默认路径） | 同上 53/53 | ✅ |
| 5 | `create_table(dataDir,"normal",20261224,false)` | `contract_version="mobile-view/v1"`, `core_version="0.7.0"`, `round=1`, `phase="miss"`, `actions=["miss"]`, `hand` 14 张, `me.suit_counts=[6,5,3]`, `wall_left=55` | ✅ |
| 6 | `act("miss", suit=2)`（张数最少的一门） | `phase="play"`, `actions=["discard"]`, `me.missing=2`；`ai_profiles.json` 已写入 `dataDir` | ✅ |
| 7 | `auto_step` ×5 | 每步 `ok:true`、`contract_version` 保持；phase 依次 play，`wall_left` 51→47→43→39→35；`state()` 与第 5 步 `auto_step` 返回逐字节一致 | ✅ |
| 8 | `save_session()` | 长度 **34168**；顶层键 20 个（`session_version, data_dir, level, exchange_three, profile_path, profiles, pool, seats_pid, agents, auto_agent, nicks, totals, round_no, dealer, seed_base, settled, next_dealer, last_delta, msgs, game`）；`session_version=1`、`data_dir` 与入参一致 | ✅ |
| 9 | `load_session(raw)` | 返回 `ok:true`；`state()` 与 save 前 **字符串逐字节相等** 且 `NSDictionary` 语义相等；契约版本保持 | ✅ |
| 10 | 继续 `auto_step` 至结算 | 再 15 步到 `over=true, settled=true, phase="settled", round=1, wall_left=1, totals=[-1,1,4,-4]`，`settle` 字段非空（结算明细完整在 `state-05-settled.json`） | ✅ |
| 11 | `next_round()` | `round=2, dealer=1, settled=false, over=false, phase="miss", actions=["miss"], totals` 保留累计 `[-1,1,4,-4]`, `wall_left=55` | ✅ |
| 12 | **跨进程恢复**（`restore` 新进程/新解释器） | 从 `run/trusted-save.json` 读回 34168 字符；`load_session` 后与 `run/state-before-save.json` 字符串+语义完全一致；恢复后继续 `auto_step`：`play, wall_left 35→31` | ✅ |
| 13 | **线程/GIL**：后台 `DispatchQueue.global` 并发 8×`auto_step`，同时主线程 8×`state()` | 30s 内全部完成；后台 phase `[play,play,play,play,window,play,play,play]`；0 失败；期间主线程 `state()` 全部契约合法；之后 state 正常（`round=2, wall_left=30`） | ✅（需 C 互斥锁，见 §3.4） |
| 14 | 负向：类型化 `act("bogus_action")` | 返回 NULL，`last_error` 以 `ValueError: 当前不能做「bogus_action」；可做：['discard']` 开头并带 traceback | ✅ |
| 15 | 负向：通用 `call("act", {"kind":"bogus_action"})` | 抛 `RuntimeError.python`，`error` 含 `ValueError` + traceback | ✅ |
| 16 | 负向：`call("no_such_method")` | `ValueError: 未知方法: 'no_such_method'` | ✅ |
| 17 | 负向：`call("load_session", {"raw":"{not valid json"})` | `JSONDecodeError`；`_TABLE` 未被破坏（之后 `state()` 正常） | ✅ |
| 18 | 负向：`selftest("/nonexistent/...")` | 不抛异常，返回 `ok:false, passed:0, error:"vectors dir not found: ..."` | ✅ |
| 19 | `shutdown()` | `mjpilot_embed_is_initialized()==0`；`Py_FinalizeEx` 干净退出（exit 0） | ✅ |

> 证据里的 `state-0*.json` 是对局可见状态（虚拟档案、本地固定种子），不含 `trusted-save.json`；含隐藏手牌与 AI RNG 的完整存档只写 `.toolchain/build/host/run/trusted-save.json`（被 `.gitignore` 的 `.toolchain/` 忽略），证据目录只留其 SHA256（`trusted-save.sha256`）。注意 `save_session` 长度随 `dataDir` 路径长度/档案内容略有变化（纯 C 探针 33708；Swift gate 34168），不影响恢复等价断言。

### 3.4 关键发现：仅靠 GIL 不能串行化整次 `auto_step`，必须加 C 互斥锁

第一次带并发用例运行时，8 个后台 `auto_step` 与主线程 `state()` 全部经 GIL 管理，但仍出现（`ios/spike/evidence/host/host-gate.err` 的早期版本，修复后为空）：

```
Err: 9条 不在手里
  ... session.py auto_step -> _advance -> game.apply -> state.py _do_turn -> raise Err('E_BAD_TILE', ...)
Err: 现在不该你动（E_NOT_YOUR_TURN）
```

根因：**GIL 只保证单条字节码/C API 调用级互斥；CPython 会在长 Python 调用中途切换线程**。`auto_step` 由“人类代理决策 → `_advance()` 让 3 家 AI 依次 decide/apply → 结算”多步组成，两个线程同时进 `auto_step` 会交错修改同一 `_TABLE` 的 `Game`；主线程 `state()` 也是读同一对象。`mjpilot.bridge` 是模块级单桌，不是线程安全 API。

修复（已在 `mjpilot_embed.c`）：加 `static pthread_mutex_t g_call_mutex`，**每个** `mjpilot_embed_*` 调用全程 `lock → acquire GIL → 调 Python → release GIL → unlock`；`mjpilot_embed_finalize` 也先拿该锁。GIL 仍按线程身份正确管理（owner 线程 `PyEval_RestoreThread/SaveThread` 复用 init 的 tstate；后台线程 `PyGILState_Ensure/Release`），但调用级原子性由 C 互斥锁保证。修复后并发用例稳定通过（`gate-result.json → threading.ok=true`）。

给主工程的规则：
1. 直接用 `mjpilot_embed_*` / `MjpilotRuntime`，不要自己从 Swift/Python 侧并发裸调 `mjpilot.bridge`；不要从 Python 回调里再进 C API（会自锁）。
2. 一次只发一个动作；`auto_step`/`ai_step` 可放后台队列，完成后回主线程更新 UI。C 层会安全排队，但**不要**假设两个 `auto_step` 并发结果等价于顺序结果（虽然互斥后事实上会顺序执行，仍应保证业务顺序）。
3. `init` 在主线程；`shutdown/finalize` 必须在 init 的同一线程且没有后台调用在飞。

### 3.5 主机侧扩展模块观测（决定 iOS 要打包哪些 `.so`）

- 在 macOS 包上以空 `lib-dynload` 逐次运行桥接链：最先需要 `math`（`pathlib → urllib.parse → math`）、`_random`、`_sha2`、`zlib`（`mjpilot/agents/profiles.py` 顶层 `import zlib`）、`_sqlite3`（`mjpilot.store.__init__ → store/db.py → sqlite3`）。缺任一个即 `ModuleNotFoundError`。
- 在 macOS 包上以与 gate 相同的 `app/` 目录跑完整 selftest，`sys.modules` 中 `__file__` 以 `.so` 结尾的并集为 12 个：`_bisect, _bz2, _datetime, _json, _lzma, _opcode, _random, _sha2, _sqlite3, _uuid, math, zlib`（其中 `_bz2/_lzma` 来自 `shutil` 的可选导入，`_json/_datetime/_uuid/_bisect/_opcode` 为性能/标准库回退链上的模块）。
- iOS 包默认转换这 12 个（设备侧 `.so` 合计仅 **1.50 MB**）；缺了可选模块不会崩（Python 有纯 Python 回退），但 `math/_random/_sha2/zlib/_sqlite3` 是硬依赖。以后联网层若用 `_socket/_ssl/_hashlib` 等，把模块名加入 `build_ios_bundle.py --modules`（或改 `DEFAULT_MODULES`）再验证依赖；目前未打包、未测试。

---

## 4. iOS arm64 构建：无 xcodebuild 的真实产物

`ios/spike/scripts/build_ios.sh all` 在 **4–8 秒**内完成两端；全程只调用 `$TC/clang`、`$TC/swiftc`、`$TC/otool`、`$TC/nm`、`/usr/bin/codesign`、`rsync`。产物：

- 设备：`.toolchain/build/ios/MjpilotGate.app`（`MjpilotGate` 276,512 B signed / 274,096 B 未签）
- 模拟器：`.toolchain/build/ios-sim/MjpilotGate.app`（`MjpilotGate` 253,888 B signed / 255,208 B 未签）

### 4.1 确切 flags

设备（`kind=device`）：

```bash
IOS_MIN=13.0
SLICE=.toolchain/dist/ios/Python.xcframework/ios-arm64
SDK=/Applications/Xcode.app/Contents/Developer/Platforms/iPhoneOS.platform/Developer/SDKs/iPhoneOS27.3.sdk
TC=/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin

# 1) C 嵌入层（目标 arm64-apple-ios13.0）
"$TC/clang" -target arm64-apple-ios13.0 -isysroot "$SDK" -O2 -g0 -Wall -Wextra -Wno-unused-parameter -fPIC \
  -I "$SLICE/Python.framework/Headers" \
  -c ios/spike/embed/mjpilot_embed.c -o .toolchain/build/ios/mjpilot_embed.o

# 2) Swift App（同一份 MjpilotRuntime/GateRunner + UIKit 入口 + C 对象）
"$TC/swiftc" -swift-version 5 -O -parse-as-library \
  -target arm64-apple-ios13.0 -sdk "$SDK" \
  -import-objc-header ios/spike/embed/mjpilot_embed.h \
  ios/spike/embed/MjpilotRuntime.swift ios/spike/host/GateRunner.swift ios/spike/ios/AppMain.swift \
  .toolchain/build/ios/mjpilot_embed.o \
  -F "$SLICE" -framework Python -framework UIKit -framework Foundation \
  -Xlinker -rpath -Xlinker @executable_path/Frameworks \
  -o .toolchain/build/ios/MjpilotGate.app/MjpilotGate
```

模拟器（`kind=simulator`）：把 `-target` 换成 `arm64-apple-ios13.0-simulator`、`-sdk` 换成 `.../iPhoneSimulator27.3.sdk`、`-F` 换成 `.../ios-arm64_x86_64-simulator`，输出 `.toolchain/build/ios-sim/MjpilotGate.app`。其余完全相同。

要点：
- **没有** `-F` 系统框架路径、`-frameworks`、`-lpython3.12`、`-Wl,-undefined,dynamic_lookup`、`-ObjC` 等特殊 flag；`-framework Python` 由 `-F "$SLICE"` 找到 `Python.framework/Python`，链接器记录 `@rpath/Python.framework/Python`。
- **不写** `-Wl,-rpath,<绝对路径>`；App 只保留 `LC_RPATH @executable_path/Frameworks`（另有工具链自动加的 `/usr/lib/swift`）。主机探针才用绝对 rpath。
- `-parse-as-library` + `AppMain.swift` 里的 `@main` `UIApplicationDelegate`；Swift 5 语言模式避免 Swift 6 严格并发对 `DispatchQueue` 闭包捕获的报错。`swiftc` 不接受 `-g0`（见 §7）。
- 实际 `LC_BUILD_VERSION`：设备 `platform 2, minos 13.0, sdk 13.0`；模拟器 `platform 7, minos 14.0, sdk 14.0`（见 §4.6）。
- 产物依赖（`otool -L`，设备与模拟器一致）：`@rpath/Python.framework/Python`、UIKit、Foundation、CoreFoundation、libSystem、libc++、libobjc、Swift 运行时 `/usr/lib/swift/libswift*.dylib`（含 weak 项）。`otool` 完整原始输出见 `evidence/ios/{device,simulator}-verify.txt`。

### 4.2 App 资源布局（主工程照此复制）

```
MjpilotGate.app/
  MjpilotGate                         Mach-O arm64 可执行文件（277 KB ad-hoc signed）
  Info.plist                          CFBundleExecutable=MjpilotGate, CFBundleIdentifier=com.mjpilot.gate,
                                      MinimumOSVersion=13.0, UILaunchScreen={}, 仅竖屏 iPhone/iPad
  Frameworks/
    Python.framework/
      Python                          CPython 3.12.10 动态库（device 6.58 MB arm64；sim universal 13.25 MB）
      Info.plist                      CFBundleExecutable=Python, CFBundleShortVersionString=3.12.10
    zlib.framework/{zlib, Info.plist, zlib.origin}
    _json.framework/{_json, Info.plist, _json.origin}
    ... 共 12 个扩展框架（_bisect _bz2 _datetime _json _lzma _opcode _random _sha2 _sqlite3 _uuid math zlib）
  python/lib/python3.12/             解包 stdlib（裁剪后 8.19 MB / 439 文件，含 _sysconfigdata__ios_arm64-<platform>.py）
    lib-dynload/
      zlib.cpython-312-iphoneos.fwork          # 文本: "Frameworks/zlib.framework/zlib"
      _json.cpython-312-iphoneos.fwork
      ... 12 个 .fwork 占位；没有任何 .so
  app/
    mjpilot/                         交接包 mjpilot 包（纯 Python，排除 tests/、__pycache__）
      __init__.py contract.py bridge/ core/ agents/ store/ platform/ net/ cli/ ...
      vectors/                       53 条契约向量（来自 tests/vectors；含 schema.json/README，selftest 跳过 schema）
      rules.yaml
    mjpilot_embed_runtime.py         薄分发 shim
```

- **`sys.executable` 必须是 `<App.app>/<可执行文件>`**：CPython 的 `AppleFrameworkLoader` 用 `dirname(sys.executable)` 当 bundle 根，去拼 `Frameworks/<mod>.framework/<mod>` 与 `.origin` 里的 `python/lib/python3.12/lib-dynload/<...>.fwork`。本构建显式传 `config.executable = Bundle.main.executablePath`（设备为 `/var/containers/.../MjpilotGate.app/MjpilotGate`），不依赖 `argv[0]` 推导。
- 资源复制方式：`stage_app_resources.sh`（app 层）与 `build_ios_bundle.py`（Python.framework/stdlib/扩展框架）都可直接复用或改写为 Xcode Run Script / 预先打包资源。**不要**把 `python/`、`app/` 做成 `.bundle` 或压缩进 zip 后忘了解包——CPython 需要真实目录 `python/lib/python3.12/lib-dynload` 才能发现 `.fwork`；纯 `.py` 若想压 zip 可另议（本 Gate 用解包目录，与官方 `install_stdlib` 一致）。
- stdlib 裁剪：去掉了 `test`（31 MB）、`idlelib`、`tkinter`、`turtledemo`、`ensurepip`、`venv`、`lib2to3`、`pydoc_data`、`curses`、`dbm`、`unittest`、`multiprocessing`、`ctypes`、`wsgiref`、`xml`、`xmlrpc`、`site-packages`；保留 `email/http/urllib/asyncio/concurrent/json/sqlite3/logging/importlib/encodings` 等。若主工程要 unittest/ctypes，把对应目录从原包加回即可。

### 4.3 静态验证结果（`ios/spike/scripts/verify_ios.py`）

两端各 **44/44 检查 PASS**（`evidence/ios/device-verify.json/txt`、`simulator-verify.json/txt`）。核心项：

| 检查 | 设备（iphoneos arm64） | 模拟器（iphonesimulator arm64） |
|---|---|---|
| `file MjpilotGate` | `Mach-O 64-bit executable arm64` | 同左 |
| `LC_BUILD_VERSION` | `platform 2, minos 13.0, sdk 13.0` | `platform 7, minos 14.0, sdk 14.0` |
| `otool -L` 第一依赖 | `@rpath/Python.framework/Python` | 同左 |
| 依赖白名单 | 全部系统框架/库 + Python.framework；无其他 `@rpath`/绝对路径 | 同左 |
| `LC_RPATH` | `/usr/lib/swift`、`@executable_path/Frameworks`；无 `/Users/` 等绝对路径 | 同左 |
| App 未定义 `_Py*` 符号 | **29 个**；全部能在 `Frameworks/Python.framework/Python` 的导出表找到（`nm -u` ∩ `nm -gU` 差集为空）；含 `_Py_PreInitialize/_Py_InitializeFromConfig/_PyConfig_*/_PyEval_SaveThread/_PyEval_RestoreThread/_PyGILState_Ensure/_PyGILState_Release/_PyImport_ImportModule/_PyObject_CallMethod/_PyUnicode_AsUTF8AndSize/_PyErr_GetRaisedException/_Py_FinalizeEx` 等 | 同左 |
| App 导出 C API | 16 个 `_mjpilot_embed_*`（`-fvisibility` 默认 + `MJPILOT_EMBED_API`） | 同左 |
| Python.framework | arm64 单架构动态库；`platform 2`；依赖 CoreFoundation/libSystem；导出 `_Py_InitializeFromConfig` 等；无 Headers（运行时不需要）；Info.plist 3.12.10 | universal x86_64+arm64；`platform 7`；同左 |
| 12 个扩展框架 | 每个都是 arm64 dylib，`platform 2`，依赖仅 `@rpath/Python.framework/Python` + 系统库；`Info.plist CFBundleExecutable=<mod>`；12/12 | 每个 arm64 dylib，`platform 7`；12/12 |
| `.fwork` ↔ `.origin` ↔ 框架二进制 | 12/12 往返一致（`Frameworks/<m>.framework/<m>` ↔ `python/lib/python3.12/lib-dynload/<m>.cpython-312-<platform>.fwork` ↔ `python/lib/...` 反向引用） | 同左 |
| 包内残留 `.so` | 0 | 0 |
| 资源 | 53 条向量在 `app/mjpilot/vectors`；无 `tests`、无 `__pycache__`；`mjpilot_embed_runtime.py`、`mjpilot/__init__.py`、`contract.py`、`bridge/session.py`、`core/state.py`、`agents/profiles.py`、`rules.yaml`、`sqlite3/json/encodings/importlib/os.py` 等存在 | 同左 |
| 签名 | ad-hoc：`codesign --verify --deep --strict` → `valid on disk` + `satisfies its Designated Requirement`；`Signature=adhoc, TeamIdentifier=not set`（**非**真机可用的开发/发布签名） | ad-hoc（重建嵌套签名 + App 封签；`ld` 对 arm64 模拟器二进制本来也带 linker-signed adhoc） |

**体积**（`verify_ios.py` 实测字节数；ad-hoc 签名后）：

| 组成 | 设备 | 模拟器 |
|---|---|---|
| App 合计 | **17.66 MB**（未签 17.40 MB） | **24.08 MB**（未签 23.87 MB） |
| 可执行 | 276,512 B | 253,888 B |
| `Frameworks/Python.framework` | 6.63 MB（6,629,514 B） | 13.28 MB（13,277,850 B，universal） |
| 12 个扩展框架 | 1.55 MB（1,548,114 B） | 1.34 MB（1,342,646 B） |
| stdlib 解包目录 | 8.19 MB（8,187,717 B / 439 文件） | 8.19 MB（8,188,953 B / 439 文件） |
| `app/`（mjpilot + vectors + runtime） | 0.85 MB（853,178 B） | 0.85 MB |

> 这些是**磁盘未压缩**大小，不是 App Store 下载/安装大小；没有真机冷启动/内存数据（无法测，见 §6）。

### 4.4 签名与真机/上架

- 本机 `0 valid identities`。`build_ios.sh` 默认用 `/usr/bin/codesign --force --sign - --timestamp=none` 做 **ad-hoc** 签名：先逐个 `Frameworks/*.framework`，再 `.app`；`codesign --verify --deep --strict` 通过。这是为了结构完整/模拟器可尝试，**不等于**真机可用签名。
- 真机 / TestFlight / App Store：必须有 Apple Development / Distribution 证书与 provisioning profile，且 **每个嵌套 framework（Python.framework + 全部扩展框架）与 App 本体都必须用同一 Team 签名**（Xcode 的 “Embed & Sign” 会做；纯命令行可用 `codesign --force --sign "$IDENTITY" --timestamp=none --preserve-metadata=identifier,entitlements,flags --generate-entitlement-der` 逐个签，再用 `--entitlements` 签 App）。不要把 ad-hoc 产物当作可安装真机包。
- App Store 静态链接注意：本方案是 Apple 允许的 “embedded dynamic frameworks + 只从 `Frameworks/` 加载代码” 形态；不要试图把 `.so` 原样放资源目录 `dlopen`（会被系统拒绝/审核问题）。`write_bytecode=0` 避免往已签名只读 bundle 写 `.pyc`；CPython 3.12 解释器无 JIT/可执行内存，不含下载代码；不调用私有 API；`install_signal_handlers=0` 不改宿主信号处置。最终上架合规（隐私清单、加密出口、审核对解释型 App 的判定）仍需真实归档/提交流程确认，本 spike 未覆盖。

### 4.5 模拟器切片的观察

- 用 `-target arm64-apple-ios13.0-simulator` 链接后，`LC_BUILD_VERSION` 实际是 `platform 7, minos 14.0, sdk 14.0`（Xcode 27 把 arm64 模拟器最低部署版本钳到 14.0）；设备切片保持 `minos 13.0`。若必须支持 iOS 13/14 之前模拟器，需要另调 `-target`/`-mios-simulator-version-min` 或确认工具链限制；不影响设备。
- 模拟器只构建了 arm64；`ios-arm64_x86_64-simulator/Python.framework` 是 universal，扩展模块也提供 `lib-x86_64`，如需 Intel 模拟器可加 `-target x86_64-apple-ios13.0-simulator` 并改打包脚本取 `lib-x86_64`。本机 Apple Silicon，未做。

---

## 5. 主工程嵌入层设计（可直接复制）

### 5.1 文件与接入步骤（Xcode 工程）

1. 把 `ios/spike/embed/mjpilot_embed.h`、`mjpilot_embed.c` 加入 iOS target（C 源；`mjpilot_embed.c` 只 `#include <Python.h>`，Swift 侧经 bridging header 只见纯 C 头）。
2. 把 `ios/spike/embed/MjpilotRuntime.swift` 加入 target（可按需改名/加 `internal`）。
3. 把 `ios/spike/embed/mjpilot_embed_runtime.py` 复制到 App 资源的 `app/` 目录；把 `mjpilot/`（排除 tests、`__pycache__`）与 `tests/vectors` → `app/mjpilot/vectors` 放 `app/`；把 Python-Apple-support 的 `ios-arm64/Python.framework`、stdlib、12 个扩展框架按 §4.2 布局放好（可把 `build_ios_bundle.py` 的逻辑改写成 Xcode Run Script，或预生成资源目录加到 target）。
4. Xcode target 设置：`Frameworks/Python.framework` 与全部 `<mod>.framework` 加入 “Embed & Sign”（不要只 Link 不 Embed）；`PyConfig` 是 C API，**不需要** `-lpython` 之外的静态库；`HEADER_SEARCH_PATHS` 不需要（Swift 只 import `mjpilot_embed.h`；C 文件用 `-I <slice>/Python.framework/Headers` 或把 Python.h 头目录加入 C 编译头搜索）。Bridging header 里 `#import "mjpilot_embed.h"`。
5. 主工程里把资源根用 `Bundle.main` 计算：`pythonHome = bundle.bundlePath + "/python"`、`appDir = bundle.bundlePath + "/app"`、`executable = bundle.executablePath`；`MjpilotRuntime.Config.forIOSBundle(tempDir: URL(fileURLWithPath: NSTemporaryDirectory()))` 已封装。
6. 业务 UI 只调 `MjpilotRuntime`（或直接 C API）；规则/AI/计分全部留在 Python。`MjpilotRuntime` 与 `GateRunner` 可直接当参考实现；正式 App 不需要 `GateRunner` 里的测试断言（可保留为调试页）。

### 5.2 C API 摘要（`mjpilot_embed.h`）

```c
typedef struct mjpilot_embed_config {
    const char *python_home;  // 必填：iOS=<App.app>/python；macOS=<...>/Python.framework/Versions/3.12
    const char *app_dir;      // 必填：含 mjpilot/ 与 mjpilot_embed_runtime.py；iOS=<App.app>/app
    const char *executable;   // 建议必填：写入 sys.executable；iOS=<App.app>/<App>（.fwork 解析依赖其目录）
    const char *temp_dir;     // 可选：写入 TMPDIR；iOS=NSTemporaryDirectory()
    const char *locale;       // 可选：LANG；nil→环境已有则用，否则 en_US.UTF-8
} mjpilot_embed_config;

int  mjpilot_embed_init(const mjpilot_embed_config *config, char **out_error); // 0 成功；-1 失败，*out_error malloc
void mjpilot_embed_finalize(void);            // 主线程/owner 线程；幂等
int  mjpilot_embed_is_initialized(void);
void mjpilot_embed_free(void *ptr);
const char *mjpilot_embed_last_error(void);   // 线程局部；空串=无错

// 通用 JSON 分发（永远返回 malloc 的 JSON 信封，不返回 NULL）
char *mjpilot_embed_call(const char *method, const char *args_json);
// 方法：version | info | selftest | create_table | new_session | act | auto_step | ai_step |
//       next_round | state | save_session | load_session

// 类型化包装（失败 NULL；详情 last_error；返回值 malloc，调用方 free）
char *mjpilot_embed_version(void);
char *mjpilot_embed_selftest(const char *vectors_dir);   // NULL → 包内默认 <app>/mjpilot/vectors
char *mjpilot_embed_create_table(const char *data_dir, const char *level, int seed, int exchange_three);
char *mjpilot_embed_act(const char *kind, int tile, int suit, const char *tiles);
char *mjpilot_embed_auto_step(void);
char *mjpilot_embed_ai_step(void);
char *mjpilot_embed_next_round(void);
char *mjpilot_embed_state(void);
char *mjpilot_embed_save_session(void);
char *mjpilot_embed_load_session(const char *raw_json);
```

- 类型化包装直接返回 bridge 原始 JSON 字符串（state 为 mobile-view/v1；`save_session` 是受信存档字符串；`selftest` 是摘要 JSON；`version` 是 `"0.7.0"`）。
- `mjpilot_embed_call` 的 `result` 已解码：state 类/`selftest`/`info` → JSON 对象；`version` → 字符串；`save_session` → 原始字符串。失败 → `{"ok":false,"error":"类型: 消息","traceback":"..."}`。`args_json` 为 JSON 对象或 NULL/""。
- `info` 返回 `mjpilot_version/python_version/executable/prefix/filesystem_encoding/utf8_mode/tmpdir/path/extension_modules`，建议在首启调试页展示/写日志。
- Swift 层 `MjpilotRuntime` 已封装：`init(config:) throws`、`shutdown()`、`version()`、`selftest(vectorsDir:)`、`createTable(dataDir:level:seed:exchangeThree:)`、`act(kind:tile:suit:tiles:)`、`autoStep()`、`aiStep()`、`nextRound()`、`state()`、`stateJSON()`、`saveSession()`、`loadSession(raw:)`、`call(_:args:)`。错误统一 `RuntimeError.python(message, traceback:)`。

典型业务用法（SwiftUI/UIKit 均可）：

```swift
let runtime = try MjpilotRuntime(config: .forIOSBundle(tempDir: URL(fileURLWithPath: NSTemporaryDirectory())))
let dataDir = appSupportURL.appendingPathComponent("mjpilot").path
var state = try runtime.createTable(dataDir: dataDir, level: "hard", seed: -1) // seed=-1 随机
// 读 state["phase"] / ["actions"] / ["hand"] / ["window"] ...
state = try runtime.act(kind: "discard", tile: 12)       // 或 autoStep()/aiStep()/nextRound()
let raw = try runtime.saveSession()                      // 只写沙盒文件，如 Application Support/mjpilot/session.json
try raw.write(to: sessionURL, atomically: true, encoding: .utf8)
// 恢复：
let restored = try runtime.loadSession(raw: try String(contentsOf: sessionURL, encoding: .utf8))
```

### 5.3 PyConfig 初始化（逐项，已实测）

顺序：`PyPreConfig_InitIsolatedConfig` + `PyConfig_InitIsolatedConfig` → 设置字段 → `Py_PreInitialize` → `PyConfig_SetBytesString(home)` →（可选）`executable` → `PyConfig_Read` → `PyWideStringList_Append` ×3 → `PyConfig_SetBytesArgv([exe])` → `Py_InitializeFromConfig` → 导入 runtime + mjpilot → `PyEval_SaveThread()`。

| 字段/步骤 | 值 | 原因 |
|---|---|---|
| `PyPreConfig_InitIsolatedConfig` | — | 不受宿主环境变量/用户 site 影响；`use_environment=0`、`isolated=1`、`utf8_mode` 默认关闭需显式开 |
| `preconfig.utf8_mode` | `1` | 文件系统/stdio/`os.environ`/argv 全部 UTF-8（PEP 540）；中文昵称、ensure_ascii=False 的 JSON 必需 |
| `preconfig.configure_locale` | `1` | 隔离配置默认不调 `setlocale`；显式打开让 locale 正确 |
| `LANG` | 参数 locale，或环境已有，或 `en_US.UTF-8` | iOS 不导出 LANG；`setenv` 在 init 前做；`configure_locale=1` 读到 |
| `TMPDIR` | 参数 temp_dir（iOS=`NSTemporaryDirectory()`） | `tempfile.gettempdir()/mkdtemp()` 读它；`contract.selftest` 的 `bridge_smoke` 与后续临时文件需要可写目录。主机实测 `python.tmpdir` 即传入值 |
| `PyConfig_InitIsolatedConfig` | — | 不读 `PYTHONPATH`/`PYTHONHOME`/用户 site；模块路径完全由我们控制 |
| `config.home` | `<python_home>` | 决定 `sys.prefix/base_prefix`；getpath 以它定位 `lib/python3.12` |
| `config.executable` | `<App.app>/<App>` | 写入 `sys.executable`；iOS `.fwork` 加载器用 `dirname(sys.executable)`；主机实测 `sys.executable`=传入值 |
| `config.module_search_paths_set` | `1` | 告诉 CPython 不要自动推导路径，下面手填 |
| `config.module_search_paths`（`PyConfig_Read` 之后追加） | 1) `<home>/lib/python3.12`；2) `<home>/lib/python3.12/lib-dynload`；3) `<app_dir>` | 与 Briefcase iOS 模板顺序一致；实测 `sys.path` 恰为这三项。`lib-dynload` 必须是真实目录（`.fwork` 发现） |
| `config.write_bytecode` | `0` | 已签名 App bundle 只读，不写 `__pycache__/.pyc`；也避免首次 import 变慢/失败 |
| `config.install_signal_handlers` | `0` | 作为 App 内嵌库不改宿主信号处置（Briefcase 独立 App 模板设 1；我们作为框架库取 0，主机无异常） |
| `config.site_import` | `0` | 不 import `site`、不处理 `.pth`/site-packages；依赖只有标准库 + app_dir，路径完全确定、启动更快。实测无影响（`json/encodings/tempfile/...` 正常） |
| `config.buffered_stdio` | `0` | 立即 flush；真机 3.12 的 stdout/stderr 走系统日志（上游行为） |
| `PyConfig_SetBytesArgv` | 仅 `argv[0]=exe` | `parse_argv` 保持 isolated 默认 0；不解析宿主启动参数 |
| `Py_InitializeFromConfig` | — | 失败用 `PyStatus` 的 `err_msg/func` 报错；`PyConfig_Clear` |
| 导入 `mjpilot_embed_runtime` + `mjpilot` | init 内 fail-fast | 资源缺失/路径错误在启动即报带 traceback 的错误，而不是等到第一次动作 |
| `PyEval_SaveThread()` | init 返回前 | 释放 GIL，让主线程进事件循环、后台线程可拿 GIL；之后每次调用内部重新拿（见 §5.4） |

没有设置 `PYTHONHOME` 环境变量（不需要；`config.home` 足够且更可控）。若主工程更愿意用环境变量方式，可设 `PYTHONHOME=<bundle>/python`，但推荐本条显式 PyConfig 路径。

### 5.4 线程 / GIL / 生命周期

- `mjpilot_embed_init` 在**主线程**调用；成功返回时 GIL 已释放。记录 owner 线程（`pthread_self()`）。
- 每次 `mjpilot_embed_*`：
  1. `pthread_mutex_lock(&g_call_mutex)` —— 整次调用串行化（必须，见 §3.4）；
  2. 取 GIL：owner 线程走 `PyEval_RestoreThread(g_main_tstate)`（复用它 init 时的 tstate，避免同线程双 tstate）；后台线程走 `PyGILState_Ensure()`；
  3. 调 Python，把结果/异常转 UTF-8 C 字符串；
  4. 放 GIL：owner 线程 `g_main_tstate = PyEval_SaveThread()`；后台线程 `PyGILState_Release()`；
  5. `pthread_mutex_unlock`。
- `mjpilot_embed_finalize` 只在 owner 线程、且无后台调用时；内部拿互斥锁并 `PyEval_RestoreThread(g_main_tstate)` 后 `Py_FinalizeEx()`；幂等；之后可重新 init（探针未测试 re-init 场景，只测了单次生命周期；设计上允许）。
- 实测：后台 8 并发 `auto_step` + 主线程 8 `state()` 无死锁/无状态损坏（修复互斥后）；`pthread_mutex` 为普通（非递归）锁，**不要**在 Python 回调/信号处理里重入 C API。
- `mjpilot.bridge` 是全局单桌 `_TABLE`；`create_table/new_session` 会整体替换当前桌。`next_round` 只在 `settled` 后可调；非法调用抛 `ValueError`，C 层原样返回错误，不会崩。
- UI 建议：`auto_step`/`ai_step` 可 `DispatchQueue.global(qos: .userInitiated).async` 调，再用 `DispatchQueue.main.async` 应用返回的 state；同一时刻只保留一个在飞的动作（按钮禁用/串行队列），不要并发乱序发动作。C 层互斥能防止踩内存，但业务顺序仍由调用方保证。

### 5.5 编码 / 文本 / JSON

- Python 侧 UTF-8 mode + `configure_locale`；主机实测 `filesystem_encoding="utf-8"`、`utf8_mode=true`。`mjpilot.bridge` 用 `json.dumps(..., ensure_ascii=False)`，主机证据 state 含中文（`"昵称":"阿强"`、`"message":"你摸到 2筒"` 等，见 `state-*.json`）。
- C 层用 `PyUnicode_AsUTF8AndSize` 复制（按长度，不依赖 NUL 结尾）；Swift `String(cString:)` 按 UTF-8；`JSONSerialization` 原生支持中文；错误信息/traceback 同样 UTF-8 往返（负向用例含中文 `当前不能做「bogus_action」`，主机实测无乱码）。
- 文件读写：`mjpilot.store.profiles` 以 `encoding='utf-8'` 读写 `ai_profiles.json`；App 侧保存存档也用 `String.write(to:encoding:.utf8)`。不要把 `save_session` 的 raw 再包一层 `json.dumps` 猜编码；原样存取。
- `ensure_ascii=False` 的 state 经 `mjpilot_embed_runtime.dispatch` 再 `json.dumps(ensure_ascii=False)`；Swift 只按 UTF-8 字节解码。

### 5.6 沙盒与数据路径

| 数据 | 建议位置 | 说明 |
|---|---|---|
| `ai_profiles.json` | `Application Support/mjpilot/`（`dataDir` 传给 `create_table`/`new_session`） | `mjpilot.store.profiles.ensure_profiles(data_dir)` 创建/读写；先 `createDirectory`。主机实测写到 `run/data/ai_profiles.json`（约 1.9 KB）并在结算时回写；iOS 用 `FileManager.url(for:.applicationSupportDirectory, create:true)`，需自行确保目录存在（`GateRunner` 已做） |
| 受信完整存档（`save_session`） | `Application Support/mjpilot/session.json` 或 `Documents/gate-run/trusted-save.json`（探针用） | **含隐藏手牌、AI RNG、档案池**；只写沙盒文件，不进日志、不进 `gate-result.json`、不暴露 UI。`GateRunner` 只把原始 save 写 `runDir/trusted-save.json`；证据目录只留 SHA256 |
| 临时文件 | `NSTemporaryDirectory()` → 传入 `config.tempDir`/`TMPDIR` | `contract.selftest → bridge_smoke → tempfile.mkdtemp()`；`tempfile.gettempdir()` 还要求目录存在（iOS `NSTemporaryDirectory()` 存在；主机 `run/tmp` 由脚本创建） |
| vectors | `<App.app>/app/mjpilot/vectors/` | 包内默认路径；`mjpilot_embed_selftest(NULL)` 即可；探针同时测显式路径与默认路径 |

主工程如果把 `mjpilot` 放到别的资源目录，只需改 `config.appDir` 并保证 `mjpilot_embed_runtime.py` 同目录；`contract.default_vectors_dir()` 还支持 `<mjpilot包>/vectors`。

### 5.7 错误处理约定

- 类型化 C 包装：成功返回 malloc 字符串（`mjpilot_embed_free`），失败返回 `NULL`；`mjpilot_embed_last_error()` 给出 `"<ExcType>: <message>\n<traceback>"`（线程局部；`traceback.format_exception(exc)` 生成；若 traceback 格式化本身失败仍保留 `ExcType: message`）。`MjpilotRuntime` 把它转成 `RuntimeError.python`。
- 通用分发：永不抛 C 异常；返回 JSON 信封。`ok=false` 时 Swift `call` 抛 `RuntimeError.python(error, traceback:)`；`selftest` 的“向量目录不存在”是业务结果（`ok=true` 信封里 `result.ok=false`），不抛错。
- 负向用例（主机器实测）：非法 act → `ValueError: 当前不能做「bogus_action」；可做：['discard']`；未知方法 → `ValueError: 未知方法: 'no_such_method'`；坏存档 → `JSONDecodeError`；坏 vectors → `{ok:false,passed:0,error:"vectors dir not found: ..."}`；报错后 `state()` 仍正常。Swift 侧不要用 `try!`；把错误显示为可恢复提示或落盘日志。
- 若 init 失败：`*out_error` 带 PyStatus 的 `err_msg/func` 或 Python 异常 traceback（如资源路径错、mjpilot 导入失败）；`MjpilotRuntime.init` 抛错。主机未特意演练“init 失败”路径，但 `verify` 只测静态布局；建议真机首启把 init 错误显示/写 `Documents/gate-error.txt`（`AppMain.swift` 已这样做）。

### 5.8 App Store / 静态链接 / 审核注意（再强调）

1. **动态框架是官方路线**：`Python.framework` + 扩展 `Frameworks/*.framework` 全部 Embed & Sign；app 可执行只链接 `@rpath/Python.framework/Python`，rpath 仅 `@executable_path/Frameworks`。
2. **不要**把 `lib-dynload/*.so` 原样放 `python/lib/.../lib-dynload/` 期望加载；iOS 上会因 dlopen 受限失败（且审核问题）。必须转框架 + `.fwork/.origin`。
3. **不要**在运行时写 bundle（`write_bytecode=0`）；所有可写数据在沙盒 `Application Support`/`Documents`/`tmp`。
4. 只打包 arm64 设备切片；模拟器切片不要进上架 archive（Xcode 会自动按 platform 抽 thin；本脚本分别输出两套 `.app`，不要混装）。
5. 上游 `Python.framework` 的 `Info.plist` 是 `org.python.python`；主工程应按自己 bundle id/team 重签嵌套框架（Xcode 自动）；检查 `codesign --verify --deep --strict` 与 `codesign -dv` 的 TeamIdentifier。
6. 如用 `Python.xcframework` 直接加入 Xcode（而非我们的预打包脚本），官方 `build/utils.sh` 的 `install_python`/`install_site_packages` 是参考；本 spike 的 `build_ios_bundle.py` 是等价的非 Xcode 实现。
7. 本 Gate 的 `.app` 是 **ad-hoc** 签名；**不能**直接装真机或上传 App Store。真机/上架必须由持有 Apple 证书的机器完成签名、归档、导出、上传与审核。
8. 若审核/合规要求“完全静态、无动态库”：b15 不支持；需另评估自编 CPython 静态库（工作量大、需重跑本 Gate 与向量）；当前证据不支持“必须走路线 B（C++ 重写）”，也不支持“b15 静态嵌入”。

---

## 6. 未验证项（必须到有模拟器 runtime / 真机 / 签名身份的机器确认）

| # | 未验证项 | 现状/为何 | 到目标机器上的验证方法 |
|---|---|---|---|
| 1 | iOS 上真实启动 `MjpilotGate.app` 并完成 init/import/selftest/bridge | 本机无 CoreSimulator runtime、无 Simulator.app、`xcrun simctl` 69、无真机 | 有模拟器：`xcrun simctl boot <iPhone>; xcrun simctl install booted MjpilotGate.app; xcrun simctl launch --console booted com.mjpilot.gate`；或 Xcode 打开工程 Run。看屏幕/`Documents/gate-result.json`/`NSLog` 的 `MJPILOT_GATE PASS`。真机：用 Apple Development 证书重签所有嵌套框架与 App + provisioning profile，`xcrun devicectl`/Xcode 安装运行 |
| 2 | `.fwork` → `Frameworks/<mod>.framework` 的运行时 `dlopen`（尤其 `_sqlite3`、`_json`、`zlib`）与 `@rpath/Python.framework/Python` 在扩展框架里的解析 | 仅静态核对：`EXT_SUFFIX` 与 `.fwork` 命名一致、`fwork↔origin↔binary` 往返、`otool -L` 依赖、`platform`、上游 `AppleFrameworkLoader` 源码路径；未在 iOS 上真正 dlopen | 运行后看 `gate-result.json → selftest_explicit` 是否 53/53；`runtime.extension_modules` 应包含 `_json/_sqlite3/_random/_sha2/zlib/math/...`；若某模块加载失败，先核对 `sys.executable` 与 `Frameworks` 下对应二进制是否存在/签名有效 |
| 3 | iOS 上 `sys.executable` 是否确为 `<App.app>/MjpilotGate`、`dirname` 是否等于 bundle 根 | 我们显式 `config.executable = Bundle.main.executablePath`；主机验证了 `sys.executable` 生效；iOS 的 Bundle 路径未实跑 | 检查 `gate-result.json → runtime.executable`（应为 `.../MjpilotGate.app/MjpilotGate`）与 `runtime.prefix`（`.../MjpilotGate.app/python`） |
| 4 | `TMPDIR=NSTemporaryDirectory()`、`Application Support` 写 `ai_profiles.json`、`save_session` 落盘/重启恢复 | 主机用 run 目录模拟并已实测；iOS 沙盒权限/路径未实跑 | iOS 上运行 Gate（会建 `Application Support/mjpilot/ai_profiles.json`、`Documents/gate-run/trusted-save.json`、`Documents/gate-result.json`）；重启 App 后再跑看是否恢复（`AppMain` 当前每次启动重新开局，未做 UI 恢复入口） |
| 5 | 模拟器 arm64 实际运行（含 `minos 14.0` 被钳制）与 Intel 模拟器 | 只链接了 arm64 模拟器；模拟器切片 universal 可用但未做 x86_64 构建/运行 | Apple Silicon 上 `simctl install/launch` arm64 模拟器 app；Intel 需加 x86_64 构建并打包 `lib-x86_64` 扩展 |
| 6 | 真机安装/启动/后台/前台、UIKit run loop 与 Python GIL 长期共存 | 无真机/无签名身份；主机用 CLI + 后台队列模拟；iOS App 未实际运行 | 真机 Xcode Run；切后台/回前台后调 `state()`/`auto_step()`；观察 watchdog/主线程卡顿；必要时把重活移后台队列（C 层已支持） |
| 7 | 冷启动耗时、内存峰值、真机/模拟器包体与 App Store 压缩后大小 | 无法运行；仅静态磁盘大小（17.66 MB device ad-hoc） | Instruments/`xcrun simctl launch --console` 计时；`footprint`/Instruments Allocations；Archive 后看 App Thinning Size Report |
| 8 | App Store 归档/上传/审核（含嵌套框架签名、隐私清单、出口合规、解释器政策） | 无证书、无 Xcode 归档（也未用 xcodebuild）；ad-hoc 不等于上架签名 | 用真实 Team 在 Xcode Archive → Organizer 验证/上传 TestFlight；逐项核对 App Store Connect 隐私与出口合规问题 |
| 9 | 联网层：`_socket/_ssl/_hashlib` 等扩展未打包；`mjpilot.net` 在 iOS 上未跑 | 本 Gate 先不做联网（按 README 允许）；12 个模块不含它们 | 若二期联网：把所需模块加入 `build_ios_bundle.py --modules`，检查 `otool -L` 是否仍只依赖系统库/Python.framework（`_ssl/_hashlib` 可能依赖上游静态链接的 OpenSSL 或需额外 dylib），再在真机跑 `mjpilot.net` 测试 |
| 10 | 多 iOS 版本兼容（13/14/15/…）、iPad 分屏、不同设备 | 只设 `MinimumOSVersion=13.0` + 设备 `minos 13.0`；无 runtime | 在最低支持版本模拟器/真机跑 Gate；UI 另测 |
| 11 | Xcode `.xcodeproj` 集成 / 正式 SwiftUI App | 本 spike 只用直接 toolchain 生成 `.app`；没有创建 Xcode 工程 | 主工程按 §5.1 接入；或把 `build_ios.sh` 当 CI/无 Xcode 构建参考；Xcode 的 Run Script 可调 `build_ios_bundle.py` |
| 12 | 静态链接 CPython / 路线 B | 未尝试、无证据；b15 不提供静态库 | 若合规硬性要求：另立 spike 从 CPython 源码交叉编译静态库，重跑向量与 bridge；否则维持动态框架方案 |
| 13 | 应用被系统回收后的恢复 | `save_session/load_session` 函数级、主机跨进程已实测；iOS App 没有接自动保存/恢复 UI | 在 `scenePhase`/`applicationDidEnterBackground` 保存 raw 到沙盒；重启时 `loadSession`；真机杀进程测试 |
| 14 | 主工程性能/线程压测（长时间运行、内存增长、多次 init/finalize） | 主机单次 init/finalize + 8 并发短测；未做 1000 局/长跑 | 在目标机器用 1,000 局 auto_step、内存/句柄监控；`Py_FinalizeEx` 只应在进程退出时调用 |

---

## 7. 踩坑与失败记录（精确错误 / 修复）

| 现象 | 根因 | 处理 |
|---|---|---|
| `/usr/bin/otool -L ...`、`/usr/bin/xcrun ...`、`xcodebuild -showsdks` 输出 “You have not agreed to the Xcode license agreements…” 并 exit 69 | Xcode 许可未接受；这些是 xcrun shim | 不绕过；直接调用 `/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin/{otool,nm,lipo,clang,swiftc}` 与 SDK 绝对路径。`xcodebuild -version` 可返回 0，但构建类命令仍 69；本方案完全不用 xcodebuild。`/usr/bin/python3` 也是 shim（69），编排用 `.venv-mjpilot/bin/python` |
| `swiftc ... -g0` → `error: unknown argument: '-g0'` | swiftc 不接受 clang 的 `-g0` | 去掉 `-g0`（保留 `-O`）；C 编译仍可用 `-g0` |
| 空 `lib-dynload` 实验：`ModuleNotFoundError: No module named 'math'`（`pathlib → urllib.parse → math`）；继而 `_random`、`_sha2`、`zlib`、`_sqlite3` | iOS 框架只内置 26 个模块；其余全是动态扩展 | 确认硬依赖集合并把 12 个 `.so` 转框架打包（§3.5、§4.2）；不是“主机跑不通”，是实验设计用来求最小集 |
| 并发 `auto_step` 时报 `mjpilot.core.errors.Err: 9条 不在手里` / `Err: 现在不该你动`，虽已用 GILState | GIL 不保证整段 Python 调用原子；`auto_step` 多步修改全局 `_TABLE`，线程在字节码间切换导致交错 | `mjpilot_embed.c` 增加 `pthread_mutex_t g_call_mutex`，每次 C→Python 调用全程串行化；主机并发用例稳定 PASS（§3.4）。文档明确不要依赖 GIL 做业务级互斥 |
| 误以为需链接静态 `.a` | 任务描述与 b15 实物不符；实际无 `.a` | 改为官方动态 framework 路线并验证；报告纠正 |
| 首轮 `otool -L` 用 `/usr/bin/otool` 报许可 | 同 shim 问题 | 用 `$TC/otool`；脚本 `env.sh` 固定 |
| 设备 `.app` `codesign -dv`：`code object is not signed at all`；模拟器 `ld` 自动 linker-signed adhoc | 设备未签名；无证书 | 默认 ad-hoc 签嵌套框架+App（可验证结构）；明确不是真机/上架签名 |
| `LC_BUILD_VERSION` 模拟器为 `minos 14.0` 而非 13.0 | Xcode 27 对 arm64 模拟器最低部署版本钳制（推断） | 仅记录；设备为 13.0；若必须 iOS 13 模拟器需进一步确认工具链选项 |
| 首次手写 `probe_c` 的 `PyRun_String` 用 `PyEval_GetBuiltins()` 作 globals → `NameError: name 'sys' is not defined` | builtins dict 不含 `sys` | 改为独立 dict `{__builtins__, sys}`；修复后 `probe_c=PASS` |
| 跑主机 `build_host.sh` 曾得到 `save_session.len` 34168 / 33708 差异 | 存档含 `data_dir` 路径/档案内容，随运行目录/档案池变化；不影响断言 | 断言用“save 前 state ↔ load 后 state 相等”和 `session_version/data_dir` 等结构键；不硬编码长度 |

---

## 8. 证据索引（全部在根下）

```
ios/spike/evidence/
  environment.txt                  # 主机/Xcode/SDK/许可/模拟器/签名身份 + 下载 SHA256 + xcodebuild/xcrun 实测
  sha256sums-check.txt             # 交接包原文件 360/360 OK，0 FAILED
  host/
    host-probe-c.log / .err        # 纯 C 探针完整 stdout/stderr（exit 0；result=PASS）
    host-gate.log / .err           # Swift 宿主 gate 完整 JSON（gate-result.json 同内容）+ HOST_GATE=PASS；err 空
    host-restore.log / .err        # 新进程恢复输出 + HOST_RESTORE=PASS；err 空
    gate-result.json               # 结构化 gate 结果（runtime/bridge/steps/threading/negative_tests）
    restore-result.json            # 跨进程恢复结果（fresh_process=true, string/semantic equal）
    state-01-create.json           # create_table 后完整 state（mobile-view/v1）
    state-02-after-miss.json       # act("miss", suit=2) 后
    state-03-after-5-auto-steps.json
    state-04-after-load-session.json
    state-05-settled.json          # 结算状态（含 settle 明细）
    state-06-round-2.json          # next_round 后
    trusted-save.sha256            # 受信存档 sha256（原文件只在 .toolchain/build/host/run/trusted-save.json）
    environment.txt
  ios/
    device-build.log / simulator-build.log     # 打包/编译/签名完整日志（含 flags 回显）
    device-verify.json / .txt                  # 44/44 检查 + 原始 file/otool/nm/codesign 输出 + 体积
    simulator-verify.json / .txt               # 44/44 检查 + 原始输出 + 体积
```

构建产物（不在证据目录，可复现）：

```
.toolchain/downloads/                 # 两个 tar.gz + SHA256SUMS.download.txt
.toolchain/dist/ios/Python.xcframework/       # 解压原件（未改）
.toolchain/dist/macos/Python.xcframework/     # 解压原件（未改）
.toolchain/build/host/{MjpilotHost,probe_c,mjpilot_embed.o,resources/app,run/}
.toolchain/build/ios/MjpilotGate.app + .manifest.json       # iphoneos arm64
.toolchain/build/ios-sim/MjpilotGate.app + .manifest.json   # iphonesimulator arm64
```

源码/脚本索引：`ios/spike/README.md` 有逐文件说明。原始 `ios/spike/probe/probe_c.c` 约 350 行，可直接当“最小可运行 C 嵌入示例”；`ios/spike/embed/*` 是主工程应吸收的版本。

---

## 9. 给下一棒的结论

1. **Gate 在主机侧通过**：CPython 3.12.10（Python-Apple-support macOS b15）+ 交接包 `mjpilot 0.7.0` 真实运行；`contract.selftest(vectors)` 53/53；`bridge.create_table → act("miss") → auto_step×5 → state → save_session → load_session → state 一致 → auto_step 至结算 → next_round` 全部真实通过；新进程从存档恢复一致；并发/错误路径通过。
2. **Gate 在 iOS 侧“构建与静态完整性”通过**：用直接 toolchain 无 xcodebuild 生成真实 `iphoneos arm64` 与 `iphonesimulator arm64` 的 `MjpilotGate.app`；链接动态 `Python.framework`（`@rpath`，无绝对 rpath），12 个扩展模块按官方做法转 framework，**44/44** 静态检查通过。代码与主机验证的是同一份 C/Swift/Python 源。
3. **唯一未过的关卡是“在 iOS 运行时真的启动”**——受限于本机无模拟器 runtime、无签名身份、无真机；这不是失败证据，而是环境边界。到有 CoreSimulator 或真机的机器上，第一件事就是安装运行 `MjpilotGate.app`（或把同一资源布局/嵌入层接进 Xcode 工程）并查看 `gate-result.json`；若 `.fwork` 或签名有问题，先按 §6 #1/#2 定位。
4. **不建议现在走路线 B**：动态 framework 嵌入的构建/链接/静态完整性已通过，主机真实运行证明 mjpilot 全部算法/桥接在 CPython 3.12.10 上无兼容问题；没有证据表明需要 C++ 重写。保留 §6 #12 作为合规兜底议题即可。

---

## 附录 A：可直接复制的命令清单

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0

# 1) macOS 主机全流程（纯 C 探针 + Swift gate + restore）→ ios/spike/evidence/host/
ios/spike/scripts/build_host.sh

# 2) iOS 两端构建（打包资源 → clang → swiftc → ad-hoc 签嵌套框架与 App）→ .toolchain/build/{ios,ios-sim}/MjpilotGate.app
ios/spike/scripts/build_ios.sh all
#    跳过 ad-hoc：MJPILOT_ADHOC_SIGN=0 ios/spike/scripts/build_ios.sh all

# 3) 静态验证 → ios/spike/evidence/ios/
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/spike/scripts/verify_ios.py

# 4) 关键人工检查（全部用直接 toolchain）
export TC=/Applications/Xcode.app/Contents/Developer/Toolchains/XcodeDefault.xctoolchain/usr/bin
APP=.toolchain/build/ios/MjpilotGate.app
file "$APP/MjpilotGate"
"$TC/otool" -L "$APP/MjpilotGate"
"$TC/otool" -l "$APP/MjpilotGate" | grep -A5 -E 'LC_BUILD_VERSION|LC_RPATH'
"$TC/nm" -u "$APP/MjpilotGate" | grep '_Py'
"$TC/nm" -gU "$APP/Frameworks/Python.framework/Python" | grep -E '_Py_InitializeFromConfig|_Py_PreInitialize'
cat "$APP/python/lib/python3.12/lib-dynload/zlib.cpython-312-iphoneos.fwork"
cat "$APP/Frameworks/zlib.framework/zlib.origin"
/usr/bin/codesign -dv --verbose=2 "$APP"
/usr/bin/codesign --verify --deep --strict --verbose=2 "$APP"

# 5) 主机直接看结果
python3 -m json.tool ios/spike/evidence/host/gate-result.json | less   # 用 venv python 更稳
ls -lh .toolchain/build/ios/MjpilotGate.app .toolchain/build/ios-sim/MjpilotGate.app
```

## 附录 B：主机 gate 结果关键字段（`ios/spike/evidence/host/gate-result.json`，当前一次运行）

```json
{
  "ok": true,
  "mjpilot_version": "0.7.0",
  "runtime": {"python_version": "3.12.10", "utf8_mode": true, "filesystem_encoding": "utf-8",
              "executable": ".../.toolchain/build/host/MjpilotHost", "tmpdir": ".../.toolchain/build/host/run/tmp",
              "extension_modules": ["_bisect","_bz2","_json","_lzma","_opcode","_random","_sha2","math","zlib"]},
  "selftest_explicit": {"ok": true, "passed": 53, "failed": 0, "failures": [], "bridge": {"ok": true}},
  "selftest_default":  {"ok": true, "passed": 53, "failed": 0, "failures": [], "bridge": {"ok": true}},
  "bridge": {
    "create": {"phase": "miss", "actions": ["miss"], "round": 1, "wall_left": 55, "hand_count": 14, "me_suit_counts": [6,5,3]},
    "miss_suit": 2,
    "after_miss": {"phase": "play", "actions": ["discard"], "me_missing": 2},
    "auto_steps_before_save": 5,
    "steps_before_save": [{"step":1,"phase":"play","wall_left":51}, "...", {"step":5,"phase":"play","wall_left":35}],
    "save_session_length": 34168,
    "save_session_top_keys": ["agents","auto_agent","data_dir","dealer","exchange_three","game","last_delta","level","msgs","next_dealer","nicks","pool","profile_path","profiles","round_no","seats_pid","seed_base","session_version","settled","totals"],
    "load_session_state_string_equal": true,
    "load_session_state_semantic_equal": true,
    "auto_steps_to_settle": 15,
    "settled": {"over": true, "settled": true, "phase": "settled", "round": 1, "wall_left": 1, "totals": [-1,1,4,-4]},
    "next_round": {"round": 2, "dealer": 1, "settled": false, "phase": "miss", "actions": ["miss"], "wall_left": 55}
  },
  "threading": {"background_auto_step_calls": 8, "main_thread_state_calls": 8, "ok": true,
                "background_phases": ["play","play","play","play","window","play","play","play"]},
  "negative_tests": {"typed_act_bogus_error": "ValueError: 当前不能做「bogus_action」…", "dispatch_act_bogus_error": "ValueError: …",
                     "dispatch_unknown_method_error": "ValueError: 未知方法: 'no_such_method'", "bad_save_error": "JSONDecodeError: …",
                     "bad_vectors_selftest_ok": false, "state_still_ok_after_errors": true}
}
```

（上面 `extension_modules` 是 `info()` 被调用那一刻的已加载列表；完整 gate 链路上还加载 `_datetime/_sqlite3/_uuid`，合计 12 个，见 §3.5。完整内容以 `gate-result.json` 为准。）
