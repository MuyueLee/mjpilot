# mjpilot v0.7.0 — Android/CLI 可靠性版本

- 版本：**0.7.0**
- Android 构建：**0.7.0-android.1**（versionCode 19）
- 发布日期：2026-12-23
- 构建机：Linux 6.8.0-155-generic · Python 3.12.3
- 运行依赖：Python 3.10+ 标准库；Android 包独立安装
- 封板标签：`v0.7.0`
- 本版变更条目：0.7.0 共 5 条（总历史 87 条，见 `CHANGELOG.md`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `RELEASE_NOTES.md` | 1K | `93b12b6f271aee6358f181bb4f224c6033d4b57b7f4aeba0de804436d1008a4f` |
| `mjpilot-0.7.0-src.tar.gz` | 19793K | `a0f0fa9cd5845a9770cde7b52b35cb514041bbfcb1f513aade3035d87e8ff505` |
| `mjpilot-android-0.7.0-android.1-release.apk` | 39302K | `a01d823566ee231b352e8209c47bdc996248c46a415ab62bea472a1075b8a556` |
| `mjpilot-client-0.7.0-win.zip` | 211K | `b2b3db19b29d668b2b5665cb977014d2b8ddc893a461bbb73bac793862deb5b8` |
| `mjpilot-client-0.7.0.tar.gz` | 145K | `f832b7f70b55d765ddec85a2855d184f2272621ee617308c766ba5bb1bac3467` |
| `mjpilot-server-0.7.0.tar.gz` | 113K | `1f7a59a39625bd29852a701dffad121a66e5c1ab38d041c25f0dc7b1d5cc4acc` |
| `mjpilot-tiles-v1.zip` | 6215K | `8f68518c666984c29e6e2e1de5bfdb974f19b7d808b1578230956e0536c67b71` |

## 校验

```bash
cd releases/v0.7.0 && sha256sum -c SHA256SUMS
```

## 说明

- 本版本是 Android/CLI 可靠性版本，iOS/鸿蒙 Phase 2 尚未纳入。
- 0.6.2 封板归档保持不变。
