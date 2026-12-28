# 崩溃弹窗可执行名与 `.app` 运行规矩（Item 82）

## 基线

- 基线：`dogray/dev-snapshot-20261225` @ `8f13d7a`
- 分支：`nexsjournal/dogray-exe-name`
- worktree：`/Users/lex/orca/workspaces/nexsjournal-dogray-exe-name/dogsc`
- 正式包 `/Applications/ARay Studio.app` 全程未改动；仅原地重建 `/Applications/ARay Studio Dev.app`。

## 改动

- `Package.swift`：主 executable product 由 `DogSC` 改为 `ARayStudio`，target 仍为 `DogSCApp`；`dogsc-mcp` 不变。
- `Resources/Info.plist`：`CFBundleExecutable = ARayStudio`；display/name 仍为 `ARay Studio`（Dev 包由脚本写成 `ARay Studio Dev`）；旧格式文档类型可见名改为 `ARay Studio 旧版项目`，UTI `cn.laogou.dogsc-project` 保留。
- `build-app.sh`：编译/复制 `MacOS/ARayStudio`，校验 `CFBundleExecutable`、arm64 与 `@executable_path/../Frameworks`；运行检测改用 `pgrep -x ARayStudio`；staging trap 增加 `lsregister -u "$app"`。
- `.github/workflows/release.yml`：Release 构建、DMG 校验、签名后架构检查同步改为 `ARayStudio`。
- `Sources/DogSCMCP/main.swift`：桥接错误文案改为 `ARay Studio bridge`。
- `docs/camera-preview-benchmark.md`：压测入口路径改为 `Contents/MacOS/ARayStudio`。
- 用户可见文案：`Localizable.strings` 中所有值已是 ARay Studio；保留的 `DogSC` 仅在查找 key 与法律归属文本中，不展示给用户。
- 新增 `Tests/DogSCAppTests/AppIdentityContractTests.swift`：锁定 Info.plist / Package.swift / 构建脚本 / CI / 可见文案契约。

## 测试与构建

```text
swift test --filter AppIdentityContractTests
Executed 3 tests, with 0 failures

swift test
Executed 49 tests, with 3 tests skipped and 0 failures
```

3 项 skipped 为原有真实录屏环境验收（需 `DOGSC_ACCEPT_PROJECT` / `DOGSC_ACCEPT_AUDIO`）。

Dev 包重建命令（沿用已验证指纹）：

```bash
ARAY_SIGNING_IDENTITY='9680D65DAB8C19AA6CA9ED65ABD7FFC60F648A48' bash build-app.sh
```

产物核验（2026-12-25 23:42 CST）：

- Bundle：`/Applications/ARay Studio Dev.app`，`com.araystudio.app.dev`，`0.4.1 (25)`，`CFBundleName`/`CFBundleDisplayName = ARay Studio Dev`，`CFBundleExecutable = ARayStudio`。
- 可执行文件：`Contents/MacOS/ARayStudio`（arm64，`@executable_path/../Frameworks`）与 `Contents/MacOS/dogsc-mcp`；内嵌 `Sparkle.framework/Versions/B/Sparkle`。
- 签名：`codesign --verify --deep --strict` 通过；`Apple Development: Ning Lei (WHP7WD27XU)`，`flags=0x10000(runtime)`，CDHash `08896ad91244719dab454a2dc87bab3db50a4c5a`。
- 文件时间：Info.plist `2026-12-25 23:42:14`，MacOS/ARayStudio `2026-12-25 23:42:15`。
- 哈希：`Info.plist b69ce679a4e6819db063d89d4a788fcf054b6bdf29b65358104695938ee3c0ce`；`ARayStudio 6d01f8bdb66ab5ba1cecc7cd2e97627261442142f824db4cc2ca1fbfdb35778a`；`dogsc-mcp 91dcc0ab71d34839dba5ccbeba490413557ac20d78d8fe36e51a62100077dddc`。

### 正式包未变证据

`/Applications/ARay Studio.app` 全量 266 行文件清单（mtime/size + SHA-256）构建前后完全一致，清单哈希 `2ad7c7381e711a96b85dd55442befeb3331fa6704ddf38fb784270b6e438ab5c`。正式包仍为 `0.4.1 (25)`、`CFBundleExecutable = DogSC`、mtime `2026-12-23 22:44:58`、CDHash `2d68d4cda25b6830626e1ec5f2971110e77386a2`、`ARay Studio` 主二进制 SHA-256 `6d661854fb1ff0675156460ff0c6609cdd4e346e55f730bb4ed162ec6ad34437`。

## 受控崩溃验证

对重建后的 Dev 包执行 `open -a "/Applications/ARay Studio Dev.app"`，确认 `pgrep -x ARayStudio` 命中后 `kill -SEGV`：

- 弹窗截图：`01-crash-dialog.jpg`（`ARay Studio Dev的问题报告`）。
- 标题/正文：`ARay Studio Dev的问题报告`、`“ARay Studio Dev”意外退出。`
- 明细：`Process: ARayStudio [84731]`、`Path: /Applications/ARay Studio Dev.app/Contents/MacOS/ARayStudio`、`Identifier: com.araystudio.app.dev`、`Version: 0.4.1 (25)`、`Exception Type: EXC_CRASH (SIGSEGV)`、`Termination Reason: Namespace SIGNAL, Code 11, Segmentation fault: 11`。
- 崩溃日志：`~/Library/Logs/DiagnosticReports/ARayStudio-2026-12-25-234635.ips`（同轮另有 234356、234542 两条）；头字段 `app_name=ARayStudio`、`name=ARayStudio`、`bundleID=com.araystudio.app.dev`，进程路径指向重建后的 Dev 包。日志中仅内部符号 `DogSCApp.swift`/`DogSCApplication` 保留。
- 弹窗与 `ARayStudio` 进程已关闭；复核时无 `ARayStudio` / `Problem Reporter` 进程。

## `/tmp` 与 LaunchServices 复核日志

- `/tmp`、`/private/tmp`（≤5 层）与当前 worktree 内无任何 ARay/DogSC `.app`；无 `dogsc-build.*` staging 残留。
- 已清理失效 `/tmp` 注册：`/private/tmp/aray-review-url/Probe.app`、`/private/tmp/rl/Applications/Aray Studio.app`（`lsregister -u`），并执行 `lsregister -gc`。
- 保留：`/Applications/DogSC.app`（既有上游旧包，非本次产物，未触碰）；`/Volumes/DogSC Installer` 为不存在的旧安装卷记录（非 `.app` 副本，`lsregister -u` 报 `-10814`，不做整库重建）。
- 重建后 LaunchServices 中 `/Applications/ARay Studio Dev.app` 的 `executable` 已为 `Contents/MacOS/ARayStudio`；`com.araystudio.app.dev` 仅指向该路径。
- Dock `persistent-apps` 无 ARay/DogSC/Arto 项；无 Arto 进程或安装目录。

## 后续 worker 运行规矩

1. 运行/验证只用 `build-app.sh` 产出的完整签名 `.app`（当前 Dev 路径 `/Applications/ARay Studio Dev.app`，可执行文件 `Contents/MacOS/ARayStudio`）。
2. 禁止运行或复制 `.build` 中缺少 Sparkle 的未嵌框架 App 副本；不要在仓库、worktree 或桌面保留任何 `.app` 副本。
3. 确需隔离产物时，`ARAY_APP_OUTPUT` 只能指向 `/tmp/...`，仍必须完整执行 `build-app.sh`（嵌入 Sparkle + 签名）；脚本 trap 负责删除 staging 并执行 `lsregister -u`。
4. 不触碰 `/Applications/ARay Studio.app` 等正式包；验证 Dev 包时同步复核正式包指纹/mtime 未变。
5. 受控崩溃后关闭弹窗与进程，记录 `~/Library/Logs/DiagnosticReports/ARayStudio-*.ips` 位置。
