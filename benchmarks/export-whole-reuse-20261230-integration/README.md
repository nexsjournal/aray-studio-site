# P1-2 Whole-Movie Reuse Production Integration

日期：2026-12-30
基线：`1f039dbb039b6cbb49cde51fc9531ce9e340d3be`（`origin/main`）
分支：`aray/export-whole-reuse-integrate`
被测提交：`4f11d2f68b4d5dc9c9e45763e1f3927786f11f8f`（返工 B1–B5；A/B 证据在该提交的 clean 工作区重出，证据与文档随后单独提交）
范围：整片成片复用接入生产导出链；未改 `DirectExportPipeline.swift` 与 `CameraBackgroundRenderer.swift`，未扩 P1-1/P1-3/P1-4，未改 Windows，未重建 Dev，未发布。

## 改动

- `Export/EditorExportRequest.swift`
  - `EditorExportRequestBuilder.make` 在开关开启且为视频导出、存在可用项目包路径时，冻结 `PreparedVideoReusePlan`：包含按实际 `project`（导出设置/画布/相机/混音/角色）、`outputRange`、`normalizesAudioLoudness` 构造的 `PreparedVideoFingerprintRequest`，以及稳定 owner 与 vault generation。
  - owner 由规范包路径（`standardizedFileURL.resolvingSymlinksInPath()`）的 SHA-256 生成，绑定 `PreparedVideoVaultOwner` 的规范包路径，不跨项目复用。
- `Export/VideoExporter.swift`
  - 开关关闭（request 无 reuse plan）时零指纹、零 Vault 访问，保持原直出。
- worker 在 `assets.validateCurrentVersions()` 后调用 `PreparedVideoFingerprintBuilder.evaluate` 做资格判定；lookup 前与 store 前再各重算一次完整指纹并比较 key，不以单次计算结果直接 lookup/store；`.ineligible` 直接走原直出且不构造 Vault。
  - 命中：`vault.lookup` 租约后直接 `lease.stageMovie(to: finalOutputURL, cancellation:)`（同卷 clonefile、跨卷可取消复制），不经过临时成片；命中后返回 `VideoExportResult(.hit)`，`VideoExporter.lastReuseOutcome` 提供给导出 UI。
  - 未命中：保持原直出与原子 promote；完整成片发布成功后才 best-effort `vault.store`；存储失败只记录 `.miss(stored: false)`，不影响已成功导出。
  - 取消用 `ExportCancellationLatch` 接入指纹、Vault control 与 staging；命中 staging 取消直接终止；缓存条目完整性失败（`sourceChanged`/`invalidSource`/`incompleteCopy`）删除坏条目后回退直出；目标目录/磁盘/跨卷复制失败按原写入失败边界报错，不覆盖已有目标、不留临时残片。
  - B1：lookup 前与 store 前各重算一次完整 `PreparedVideoFingerprint`（覆盖全部依赖内容 SHA、字体、渲染环境、项目/导出参数），key 不一致即跳过 lookup/store；不再用仅元数据的 `assets.validateCurrentVersions()` 作为复用复检。
  - B2：promote 前用 `ExportFileTransaction.retainStagingSource` 固定本任务临时成片 descriptor；`PreparedVideoVault.store(source:)` 只从该 descriptor 读取，不重新打开公共 `finalOutputURL`，并发替换目标不会把其他参数产物写入本任务 key。
  - B4：复用开启时直出与命中共用 `ExportOutputErrorAdapter`（目标预检 + 输出/落盘错误归一），同场景错误类型、文案、`ExportDiagnostic` 码一致；关闭开关的直出路径保持原样。
- `Export/PreparedVideoReuse.swift`
  - 复用计划/结果/运行环境类型、`ExportOutputErrorAdapter`、`PreparedVideoReuseCleanupSummary`；生产默认走真实指纹、标准 Vault（`~/Library/Caches/ARayStudio/PreparedVideoVault`）；测试只注入 Vault root、渲染资源快照与阶段钩子，仍运行真实导出、staging 与事务。
  - 设置页清理走 `PreparedVideoReuseMaintenance.purgeCache()`：只在 `PreparedVideoVault` 命名空间内清理，不创建空缓存目录，不触碰 P1-1 监视器缓存。
- `Export/PreparedVideoVault.swift`
  - 新增 `purge(now:)`：按 owner/entry 锁逐项清理，跳过活动租约与写入，遵守 0700/0600、uid、路径校验；`prepareStandard` 可传入 Vault control 以接入取消；清理报告补充 `removedStagingBytes`。
  - B3：`PreparedVideoReuseCleanupSummary` 分别汇总已清理（entry+staging）与保留（使用中/暂不可读）的数量和字节；仅有活动租约时显示“已清理 0 项…保留 1 项”，不再误报“没有可清理的缓存”。
- `App/AppPreferences.swift`、`App/AppSettingsView.swift`
  - 新增开关 `export.prepared-video-reuse-enabled`，**默认关闭**；新增“清理成片复用缓存”动作与结果提示。
- `Export/EditorExportViews.swift`、`Editor/Shell/EditorView.swift`
  - 导出请求传入工程包路径；完成页展示实际命中/未命中与是否写入缓存。

## 返工对应（9c979ad → 4f11d2f）

- **B1 指纹复检**：`VideoExporter.performExportBody` 在 lookup 前与 store 前按内容重算完整指纹并比较同一 key；新增 `testDependencyMutationAfterEvaluationMissesLookupAndSkipsStaleStore`（评估后改外部音频）与 `testDependencyMutationDuringDirectExportSkipsStore`（直出期间改依赖）。
- **B2 store 身份**：`ExportFileTransaction.retainStagingSource` + `PreparedVideoVault.store(source:)` 从 promote 前固定的 descriptor 落缓存；新增 `testConcurrentReplacementAfterPromoteCachesOwnProductUnderOwnKey`。
- **B3 清理报告/UI**：`removedStagingBytes` + `PreparedVideoReuseCleanupSummary`，UI 分列已清理与保留；新增 `testCleanupSummaryDistinguishesActiveLeasePartialAndStagingOnly`（仅活动租约、部分清理、仅 staging、空缓存）。
- **B4 错误域**：`ExportOutputErrorAdapter.preflight/adaptOutputFailure/adaptFinalWriteFailure` 让直出与命中同场景一致，关闭开关保持原直出；新增 `testDirectAndHitShareDestinationErrorAndDiagnostic`（缺失目录对照 + ENOSPC/AVErrorDiskFull 归一 + 开关关闭直出不变）。
- **B5 A/B 证据**：A/B 用例分阶段记录 cold/warm 指纹耗时与次数，并记录被测 commit、完整命令、clean 状态、输入工程树 SHA-256 摘要、store 探针耗时；从 `4f11d2f` clean 工作区重跑生成下列证据。

## 冻结语义

- `PreparedVideoKey` 仍由基础模块的严格 allowlist 计算：项目内容、导出设置、范围、响度、依赖内容哈希、字体、渲染环境任一变化都会换 key；首版无 HTML/脚本/状态化项目才有资格。
- Vault `generation` 固化为 `PreparedVideoReusePlan.currentGeneration = 1`；需要整体作废旧缓存时递增该值（key 自身还有算法/格式版本与渲染环境版本）。
- 指纹在导出 worker 内计算，lookup 前与 store 前各重算一次并比较完整 key，避免主线程阻塞且可被取消；评估后或直出期间源文件变化时不会命中旧 key 或写入旧 key。

## 自动化

- 新增 `Tests/DogSCAppTests/PreparedVideoReuseIntegrationTests.swift`（13 项，生产路径 `EditorExportRequestBuilder` + `VideoExporter.performExport/export`）：
  - 首次直出落 Vault、二次同参 clonefile 命中且产物 SHA-256 一致；
  - 改字幕/混音/音轨角色（分段音频覆盖）/导出设置/画布/相机/源文件版本逐项 miss；
  - HTML、Vision 背景+美颜、缺字、未知字体均 ineligible 且直出、不创建/访问 Vault；
  - 关开关零指纹/零 Vault 调用，默认开关为关；
  - 缓存损坏/缺失后 miss 并重建，再次命中；
  - store 失败不影响已发布成片；
  - 命中取消、copy ENOSPC、目标目录缺失均保留已有目标、无临时残片，缓存与源文件哈希不变。
  - B1–B4 新增回归：评估后/直出期间改依赖、同目标并发替换归属、清理摘要四态、直出/命中错误域与诊断一致。
- `PreparedVideoVaultTests.testPurgeRemovesUnlockedEntriesAndKeepsActiveLease` 覆盖清理保护活动租约。
- 定向：`swift test --filter 'PreparedVideoReuseIntegrationTests|PreparedVideoVaultTests|PreparedVideoKeyTests|ExportMovieStagingTests'` → **71 tests，0 failures**（RecorderCore 23 + DogSCApp 48：集成 13 / Vault 24 / staging 11）。
- 完整：`swift test` → **203 tests，0 failures**（RecorderCore 55 + DogSCApp 148，其中 1 项为需环境变量开启的真实 A/B 用例被 skip）。
- `swift build`：通过。

## 真实成片 A/B

工程：只读复制 `屏幕 · 2026-12-29 15-50-59.arayproj` 到 `/tmp/aray-p12-ab-1798578108/Simple.abayproj`。为进入 P1-2 严格 allowlist，仅将相机背景改为“关闭”、美颜清零（原工程 `recordsCamera=false`，无相机素材）；时间线、变焦、画布壁纸、混音、H264/60fps/原始分辨率导出设置均保持原样。

输入工程摘要：`d7d6aa7bde193d5602aced0a062a4fa3dc2947967edd239bb459085758528da7`（8 个文件，177,330,402 bytes）。参数：60.823s，3600×2338@60，H.264 + AAC 48k 立体声；同一 `VideoExporter.performExport` 生产路径与 Vault 代码，Vault 使用临时目录。

复现命令（记录于 metrics.command；`sourceTreeClean=true`，`gitCommit=4f11d2f68b4d5dc9c9e45763e1f3927786f11f8f`）：

```bash
ARAY_P12_AB_PROJECT=/tmp/aray-p12-ab-1798578108/Simple.abayproj \
ARAY_P12_AB_DIR=/tmp/aray-p12-ab-final2-out \
swift test --filter PreparedVideoReuseABTests
```

| 场景 | 耗时 | 结果 |
| --- | ---: | --- |
| 开关关闭冷导（cold 前） | 79.169s | 直出 |
| 开关开启冷导（指纹+直出+写 Vault） | 63.726s | miss(stored: true)，指纹 3 次共 0.278s |
| 开关关闭冷导（cold 后复测） | 62.584s | 直出 |
| 同参二次导出 | **0.383s**（冷导的 0.60%） | hit(cloneFile, 311,130,317 bytes)，指纹 2 次共 0.187s |

冷导回退：对比冷导后复测的最快基线为 `+1.141s`（1.8%，与指纹 0.278s + 独立 store 探针 0.168s + 锁/fsync 同量级）；对比两次基线均值 `-7.151s`。本机两次基线相隔一次冷导波动约 16.6s（编码器/系统负载抖动），因此同时保留双基线，按较保守的 +1.141s 记录。

产物校验：

- 冷导与复用产物大小均为 311,130,317 bytes，SHA-256 均为 `5f7a5dfb802c2a69995e507925208fe92b65c440eca6edb3cda2f6abbdaedcb6`（开关关闭独立编码产物为 `1c33e203…`，编码非确定性不影响复用一致性）。
- `ffprobe` 三份产物一致：H.264 3600×2338 60fps 3650 帧、AAC 48k 立体声 2854 帧、时长 60.823333s。
- `ffmpeg -v error -i <out> -f null -` 三份产物全部退出 0、stderr 0 字节（全量解码）。

证据：`evidence/ab-metrics.json`、`evidence/ab-run.txt`、`evidence/ffprobe.txt`、`evidence/sha256.txt`、`evidence/decode-check.txt`、`evidence/commands.txt`、`evidence/targeted-tests.txt`、`evidence/swift-test.txt`、`evidence/swift-build.txt`。

## 剩余风险

- 命中复用发布的文件沿用 Vault 内 `0600` 权限（直出产物为默认 umask 的 `0644`）；不影响所有者播放/分享入口，后续可在发布边界统一。
- 复用命中与 store 前各多一次完整指纹重算（本次 311MB 成片命中前 2 次共 0.187s、冷导 3 次共 0.278s；store 探针 0.168s）；素材更大时该成本按内容读取线性增长。
- 本机真实 A/B 的编码耗时有明显系统负载抖动（两次基线 62.6–79.2s），冷导回退以双基线中较保守的 +1.141s 记录，未做多次隔离跑分。
- 首版严格 allowlist 仍排除 HTML/脚本、独立源、独立相机轨、Vision 背景与美颜；真实用户工程多数需关闭这些状态后才可复用。
- 未做真实外置 exFAT/SMB 掉盘、内核级磁盘写满与强杀进程压测；以 fd 注入 ENOSPC、目标目录缺失、取消检查点与既有 staging 测试覆盖边界。
