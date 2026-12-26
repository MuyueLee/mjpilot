# 开发、测试与发布

> 仓库总览见 [README](../README.md)，使用说明见 [user-guide.md](user-guide.md)，文档索引见 [docs/README.md](README.md)。

## 环境

- Python **3.10+**；核心、AI、网络、存储使用标准库。
- `PyYAML` 仅用于 CLI 的 `--rules` 配置和少数测试：`python3 -m pip install -r requirements-dev.txt`。
- Android：Linux/macOS 上使用 Android SDK + Gradle，构建入口见 [android/README.md](../android/README.md)。
- iOS：macOS + Xcode，构建/运行见 [ios/README.md](../ios/README.md)。
- 鸿蒙：尚未实现；开发环境与 Gate 见 [design/20-multiplatform-maintenance-plan.md](../design/20-multiplatform-maintenance-plan.md)。

## 测试基线

```bash
cd <仓库根目录>
python3 -m unittest discover -s mjpilot/tests -t .
python3 tests/run_vectors.py
python3 -m mjpilot vectors
python3 tools/fuzz_games.py --count 1000 --seed 9000
```

- 2026-12 的构建机基线：Python 侧 **840 tests**；部分 `test_package` 用例没有 `dist/` 构建产物时会跳过。先运行 `bash deploy/build_packages.sh` 可补齐测试输入。
- 契约向量共 **53** 条（50 局完整动作 + 3 条规则），实现位于 [mjpilot/contract.py](../mjpilot/contract.py)，数据位于 [tests/vectors/](../tests/vectors/)。
- 跨平台只依赖 Python 核心；Android 通过 Chaquopy、iOS 通过 CPython 3.12 嵌入，均不应复制规则/计分/AI。

## 打包与部署

```bash
bash deploy/build_packages.sh        # 生成 dist/：CLI / Windows / 服务端包
python3 -m mjpilot serve --host 0.0.0.0 --port 9700 --fill-ai
python3 -m mjpilot join --host <SERVER_IP> --port 9700 --plain --nick 玩家
```

公网部署使用 TLS 与 APP 内置认证：`MJPILOT_TLS_CERT` / `MJPILOT_TLS_KEY` 指向服务端证书链和私钥，`MJPILOT_APP_SECRET` 保存客户端内置共享密钥；`join` 默认启用 TLS + APP 认证，本地明文调试显式加 `--plain`。客户端固定 CA 与密钥在 `mjpilot/app_auth.py`，服务端证书必须覆盖客户端连接的 IP/域名并包含对应 SAN。

部署说明：

```bash
bash deploy/install.sh cli            # 本机 CLI
sudo bash deploy/install.sh server    # systemd 服务端
docker compose -f deploy/docker-compose.yml up -d
```

## 版本与变更记录

- 机器可读真源：[changelog.jsonl](../changelog.jsonl)；人读版：[CHANGELOG.md](../CHANGELOG.md)，由 `tools/changelog.py render` 生成，不要手改。
- 新增一条：

  ```bash
  python3 tools/changelog.py add --kind fixed --area core/state --severity high \
      --summary "简要描述" --detail "原因与验证" \
      --files mjpilot/core/state.py --tests mjpilot/tests/test_state.py
  ```

- 校验：`python3 tools/changelog.py check`（检查 schema、版本号与 `__version__`、引用路径）。
- 预提交钩子：`bash tools/install-hooks.sh`；修改 `mjpilot/**/*.py` 时需要同步 `changelog.jsonl`。
- 版本规则与已有标签见 [releases/RELEASES.md](../releases/RELEASES.md)。当前基线：
  - 核心/CLI：`0.7.0`，标签 `v0.7.0`；
  - Android：`0.7.0-android.3`；
  - iOS：`0.7.0-ios.2`，标签 `v0.7.0-ios.2`。
- 发布归档位于 `releases/`；完整交接工作区归档不纳入 Git（GitHub 单文件 100MB 限制），可放在 GitHub Releases 或外部存储。
- 发布脚本：`python3 tools/release.py --help`；本地标签/归档流程见 [README 的版本规则](../README.md#版本与发布)。

## Android / iOS

- Android：`android/build.sh` 会先执行 `android/sync_python.sh` 同步 Python 核心与测试向量，再调用 Gradle；详见 [android/README.md](../android/README.md)。
- iOS：`ios/scripts/bootstrap.sh` 下载/校验 Python-Apple-support 并生成 Xcode 工程；`ios/MJPilot.xcodeproj` 可在 Xcode 打开；详见 [ios/README.md](../ios/README.md) 与 [docs/ios/](../docs/ios/)。
- iOS 源码已与 `0.7.0` Python 核心逐字节对照；`docs/ios/HANDOFF-REPORT.md` 记录了 Gate、模拟器/真机验证和未验证项。

## 验收

```bash
python3 -m unittest mjpilot.tests.test_acceptance -v
```

覆盖 A1–A5：规则内核、单机 CLI、联网、持久化、打包。详细说明见 [docs/acceptance-report.md](acceptance-report.md)（历史验收记录，时间与版本以文件内为准）。

## GitHub 仓库与发布注意

- 仓库公开可见，包含内部地址、个人电脑路径、Apple Team/证书信息以及测试证据；请勿再提交凭据。当前扫描未发现私钥/API Key 等真实凭据；如需隐藏历史信息需重写历史并脱敏。
- GitHub 拒绝单文件超过 100MB 的对象；完整交接 zip（约 149MB）不进入 Git，源代码/文档/安装包已在本仓库。发布大文件使用 GitHub Releases「Attach binaries」。
- `handoff/`、`.toolchain/`、`dist/`、`ios/Build/`、Android 构建目录、本地数据库与用户状态文件均不提交（见 [.gitignore](../.gitignore) 与 [ios/.gitignore](../ios/.gitignore)）。
- 当前仓库的远端为 Public；推送前检查 `git status`、tags 与可见性。

### 首次推送检查

```bash
git status --short
git log --oneline --decorate -5
git tag --sort=-creatordate | head
python3 tools/changelog.py check
python3 -m unittest discover -s mjpilot/tests -t .   # 或先 bash deploy/build_packages.sh 补 dist
# 确认没有 >100MB 的已跟踪文件 / 历史对象（GitHub 硬限制）
git ls-files -z | xargs -0 -I{} sh -c 'test -f "{}" && stat -c "%s %n" "{}"' | sort -nr | head
git rev-list --objects --all | git cat-file --batch-check='%(objecttype) %(objectname) %(objectsize) %(rest)' | awk '$1=="blob" && $3>100000000 {print}'
```

推送示例（当前远端：`https://github.com/MuyueLee/mjpilot`）：

```bash
git remote add origin git@github.com:<owner>/mjpilot.git
git push -u origin main
git push origin --tags
```

完整工作区交接 zip 不进入 Git；如需保留，可在 GitHub Releases 中作为资产上传（单个 Release 资产上限 2GB）。
