# ios/spike — CPython 3.12 嵌入 Gate 探针（可复用）

> 结论与完整证据见 [`docs/ios/gate-spike.md`](../../docs/ios/gate-spike.md)。
> 本目录是“把 CPython 3.12 嵌入 iOS App 并真实调用 mjpilot.bridge”的可运行最小实现；
> 规则/番型/计分/AI **全部**仍在交接包 `mjpilot/` 内，这里只做嵌入、资源打包与平台适配。

## 快速开始

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0

# 1) macOS 主机：纯 C 探针 + Swift→C 嵌入层 + 跨进程恢复 + 线程/负向用例
ios/spike/scripts/build_host.sh
#    → HOST_GATE=PASS / HOST_RESTORE=PASS；证据 ios/spike/evidence/host/

# 2) iOS：无 xcodebuild，直接 clang/swiftc 交叉编译 + 打包 + ad-hoc 签名
ios/spike/scripts/build_ios.sh all
#    → .toolchain/build/ios/MjpilotGate.app      (iphoneos arm64, 17.66 MB)
#      .toolchain/build/ios-sim/MjpilotGate.app  (iphonesimulator arm64, 24.08 MB)

# 3) 静态验证：44/44 检查
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/spike/scripts/verify_ios.py
#    → 证据 ios/spike/evidence/ios/{device,simulator}-verify.{json,txt}
```

前置：`.toolchain/dist/{ios,macos}/Python.xcframework` 已由
`Python-3.12-{iOS,macOS}-support.b15.tar.gz` 解压好（见 `docs/ios/gate-spike.md` §2.1）；
Xcode 在 `/Applications/Xcode.app`；主持有 `~/.venv-mjpilot` 的 Python 仅用于编排脚本。

## 目录

| 路径 | 作用 |
|---|---|
| `embed/mjpilot_embed.h` / `.c` | **主工程应吸收的 C 嵌入层**：isolated `PyConfig`、显式模块路径、GIL + `pthread_mutex` 调用串行化、UTF-8、异常/traceback 捕获。纯 C，无 UIKit/Foundation 依赖，macOS 主机与 iOS 共用 |
| `embed/mjpilot_embed_runtime.py` | **分发 shim（无任何规则）**：把 C 的调用转发给 `mjpilot.contract` / `mjpilot.bridge`；异常转 JSON 信封。复制到 `<app>/app/` |
| `embed/MjpilotRuntime.swift` | **主工程可复制的 Swift 包装**：`Config.forIOSBundle`、`init/shutdown`、`selftest/createTable/act/autoStep/aiStep/nextRound/state/stateJSON/saveSession/loadSession`、通用 `call`、`RuntimeError` |
| `host/GateRunner.swift` | 主机与 iOS 共用的 Gate 流程/断言（Foundation only；证据里只落可见 state，不落受信存档） |
| `host/MjpilotHost.swift` | macOS 主机 CLI：`gate`（完整流程）/ `restore`（全新进程从 `trusted-save.json` 恢复） |
| `probe/probe_c.c` | 纯 C 探针（不经 Swift、不经分发 shim），最小可运行 CPython C API 示例 |
| `ios/AppMain.swift` | 最小 UIKit App：启动后主线程跑同一 `GateRunner`，结果写沙盒 `Documents/gate-result.json` 并显示在屏幕；`MJPilot_GATE PASS/FAIL` 走 NSLog |
| `ios/MjpilotGate-Info.plist` | 探针 App 的 Info.plist（bundle id `com.mjpilot.gate`，最低 iOS 13.0） |
| `scripts/env.sh` | 所有路径/SDK/toolchain 直接路径（不调用 xcrun/xcodebuild） |
| `scripts/stage_app_resources.sh` | 复制 `mjpilot/`（排除 tests/`__pycache__`）+ 包内 `vectors/` + runtime shim 到 `<app>/app/` |
| `scripts/build_host.sh` | 主机一键：probe_c → embed C → Swift 宿主 → gate → restore → 证据/环境摘要 |
| `scripts/build_ios_bundle.py` | 组装 `.app` 资源：动态 `Python.framework`、裁剪 stdlib、12 个 `lib-dynload/*.so` → `Frameworks/<mod>.framework` + `.fwork`/`.origin` + Info.plist、`app/`、manifest |
| `scripts/build_ios.sh [device\|simulator\|all]` | 无 xcodebuild 一键构建；默认 ad-hoc 签嵌套框架与 App（`MJPILOT_ADHOC_SIGN=0` 可关） |
| `scripts/verify_ios.py` | 静态验证：`file`/`otool -L`/`otool -l`/`nm`/`codesign`、`.fwork↔.origin↔framework`、资源布局、体积；输出 JSON+txt |
| `evidence/` | 运行证据（主机 + iOS 静态验证 + 环境 + 校验和）；`evidence/host/trusted-save.sha256` 仅哈希，不含存档原文 |
| `evidence/ios/*-build.log` | 构建日志（回显 flags、打包清单、签名输出） |

## 主工程怎么吸收

1. 把 `embed/mjpilot_embed.{h,c}`、`embed/MjpilotRuntime.swift` 加入 iOS target（bridging header `#import "mjpilot_embed.h"`；C 文件用 slice 的 `Python.framework/Headers` 作头搜索）。
2. 资源照 `build_ios_bundle.py` 的布局放：`<App.app>/python/lib/python3.12`（stdlib）、`.../lib-dynload/*.fwork`、`<App.app>/Frameworks/{Python.framework,<mod>.framework}`、`<App.app>/app/{mjpilot,mjpilot_embed_runtime.py}`；全部嵌套 framework 设 **Embed & Sign**。
3. App 启动（主线程）：
   ```swift
   let runtime = try MjpilotRuntime(config: .forIOSBundle(tempDir: URL(fileURLWithPath: NSTemporaryDirectory())))
   let dataDir = appSupport.appendingPathComponent("mjpilot").path
   let state = try runtime.createTable(dataDir: dataDir, level: "normal", seed: -1)
   // 之后只通过 runtime 的 act/autoStep/aiStep/nextRound/state/saveSession/loadSession 操作
   ```
4. 真机/上架必须用 Apple 证书重签所有嵌套框架与 App；本目录默认是 **ad-hoc** 签名，只能做结构验证/模拟器尝试。详见 `docs/ios/gate-spike.md` §4.4、§5.8、§6。

## 重要提醒（实测定论）

- **b15 iOS 包只有动态 `Python.framework`，没有 `.a`**；`lib-dynload/*.so` 必须转 `Frameworks/<mod>.framework` + `.fwork/.origin`。不要试图静态链接或原样 dlopen `.so`。
- **GIL 不足以串行化整次 `auto_step`**（CPython 会在长调用中途切线程）：`mjpilot_embed.c` 已用 C 互斥锁把整次调用原子化；不要绕过它并发裸调 `mjpilot.bridge`，也不要从 Python 回调重入 C API。
- `sys.executable` 必须是 `<App.app>/<可执行文件>`（`.fwork` 加载器依赖其目录）；本构建显式设置。
- 未验证项（真机/模拟器运行、`.fwork` 运行时 dlopen、启动耗时/内存、上架签名与审核等）见 `docs/ios/gate-spike.md` §6；本目录的 iOS 产物只做了构建+静态验证，未在 iOS 运行时执行。
