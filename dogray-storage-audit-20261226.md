# dogRay-studio｜录后项目文件夹体积只读定位与量化

基线 `dogray/dev-snapshot-20261226` 的 `aa13fdb`，worktree `dogsc`，分支 `nexsjournal/dogray-storage-audit`。
本轮只读：仅 `du -sk` / `find` / `stat` / 读取 JSON，未改代码、未改项目或媒体、未清理/移动/删除文件、未构建或运行 App。
单位：表内 MB = 10^6 字节，MiB = 2^20 字节；`du -sk` 为 1024 字节块。

## 1. 结论先行

- 录后项目**大在原始素材本身**：4 个实测项目 98.1%–99.8% 的体积是 `media/` 下 3 个录制文件（屏幕主轨 + 摄像头轨 + 麦克风），不是缓存、预览、代理或历史版本。
- 根因是**编码码率**：`captureCodec = HEVC`、60 fps、`CaptureEncodingPolicy.videoBitrate()` 按 `像素 × 帧率 / 6` 给屏幕轨码率（4K 上限 130 Mbps），摄像头轨固定 20 Mbps 且 1920×1080 H.264。实测 154–393 MB/分钟源素材，7 分钟项目 1.70 GB、5.9 分钟项目 2.35 GB。
- 项目内可安全回收的只有 AI 工作区预览 PNG（每个已包装项目 19–28 MiB，占 0.9%–1.8%）、`project.previous.json` 滚动快照（≤0.18 MiB）与 recovery 日志（≤0.05 MiB）。**对单个项目变小的收益 <2%**。
- 真正的大头在项目外/项目间：12 个 2026-12-16 验证项目复制了同一份 1.43 GB 屏录 + 888 MB 摄像头，合计约 26.2 GiB，占 `~/Movies/DogSC/项目` 32.26 GiB 的 81%；另有 `/tmp/dogsc-accept-20261225`（1.58 GiB）、`~/Movies/DogSC/归档`（1.53 GiB）等验收/归档副本。
- **不存在**「录制完成时 vs 当前项目」的目录结构差异：录制完成即 `workspace.move()` 把 `~/Library/Application Support/DogSC/未保存项目` 里的包整体移到 `~/Movies/DogSC/项目`（同卷 rename），之后编辑器只增 `project.json` 快照、`AI/` 工作区与 `Sources/` 导入副本；`recovery/manifest.json` 的 `screenFileSize` 与当前 `media/screen-0001.mp4` 完全一致（4/4 项目），说明媒体未被重写或转码。
- `区域 · 2026-12-26 15-22-17.arayproj` 与「最新录制项目」（12-26）**在本机找不到**：`find ~ -maxdepth 6 -iname '*2026-12-26*' -o -iname '*15-22-17*'` 无项目包；`~/Movies/DogSC/项目` 最新是 12-24 23-39-46；`/tmp` 里只有 12-26 00:41 的 `full30.dogscproject`（40 MiB，验收用假项目）。推测已被删除/移到他处，**不确定**，需南孚确认样本来源。

## 2. 真实项目体积表（4 个，按时间倒序）

| 项目 | 时长 | 总大小 | 文件数 | media/ | AI/ | events/ | recovery/ | 根文件 | MB/分钟源素材 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `屏幕 · 2026-12-24 23-39-46.arayproj` | 7.01 min | 1700.8 MB / 1622.0 MiB | 8 | 1698.0 MB (99.84%) | 0（仅空目录） | 2.24 MiB | 0.05 MiB | 0.35 MiB | 242.2 |
| `区域 · 2026-12-24 23-29-02.arayproj` | 2.59 min | 399.3 MB / 380.8 MiB | 8 | 398.5 MB (99.80%) | 0（仅空目录） | 0.72 MiB | 0.02 MiB | 0.03 MiB | 153.7 |
| `屏幕 · 2026-12-22 16-18-17.arayproj` | 6.22 min | 1643.5 MB / 1567.4 MiB | 117 | 1612.0 MB (98.08%) | 28.64 MiB (1.83%) | 1.21 MiB | 0.04 MiB | 0.13 MiB | 259.1 |
| `屏幕 · 2026-12-16 08-35-34.arayproj` | 5.92 min | 2347.2 MB / 2238.4 MiB | 104 | 2325.1 MB (99.06%) | 19.69 MiB (0.88%) | 1.16 MiB | 0.04 MiB | 0.14 MiB | 392.8 |

按大类拆分（MiB / 占比）：

| 项目 | 屏幕主视频 | 摄像头轨 | 麦克风 | AI 预览/会话 | AI 素材库 | 指针事件 | 项目文件/快照 | recovery | 其它 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 12-24 23-39-46 | 616.69 (38.0%) | 996.31 (61.4%) | 6.36 (0.39%) | 0 | 0 | 2.24 (0.14%) | 0.35 (0.02%) | 0.05 | 0 |
| 12-24 23-29-02 | 131.78 (34.6%) | 245.88 (64.6%) | 2.35 (0.62%) | 0 | 0 | 0.72 (0.19%) | 0.03 (0.01%) | 0.02 | 0 |
| 12-22 16-18-17 | 644.02 (41.1%) | 890.48 (56.8%) | 2.86 (0.18%) | 28.05 (1.79%) | 0.55 | 1.21 (0.08%) | 0.13 | 0.04 | 0.04 |
| 12-16 08-35-34 | 1367.40 (61.1%) | 847.26 (37.9%) | 2.73 (0.12%) | 19.33 (0.86%) | 0.32 | 1.16 (0.05%) | 0.14 | 0.04 | 0.04 |

关键事实：

- **无**预览/代理视频、无缩略图目录、无波形目录、无导出成品、无 undo/历史版本目录、无快照目录、无 `.build`/备份目录写在项目包内；4 个项目均无隐藏临时文件残留（除 `AI/素材/.dogsc-library.json` 索引）。
- `AI/工作区/<thread>/` 下是 `preview-canvas-*.png`（`canvas_snapshot`）、`preview-*.png`（`html.preview`）、`attachments/*-pasted.png`、`AI/conversations/*.json` 会话与 `AI/素材/{动效,音频}/` 里的 `.html`/`.m4a`；12-22 项目 78 张 PNG 共 28.05 MiB（平均 368 KiB），12-16 项目 76 张共 19.33 MiB（平均 260 KiB）。`AI/工作区/.../conversations` 与 `AI/素材/.dogsc-library.json` 合计 <0.1 MiB。
- 波形/缩略图/filmstrip 全部是**内存或外部缓存**：`EditorTimelineWaveformCache` 写 `~/Library/Caches/cn.laogou.dogsc/Waveforms/*.plist`（≤6000 Double，entryLimit 24），`EditorTimelineFilmstrip` 的 `@State [Int64: CGImage]` 是内存态，`WallpaperThumbnailLoader` 走 `NSCache`。因此「按需生成波形/缩略图」这一优化项在**项目包内没有可省的体积**。
- 4 个项目 `project.json` 均 ≤0.18 MiB，`project.previous.json` 是同尺寸的滚动快照；`recovery/recording-performance.jsonl` 18–49 KiB，每 2 秒心跳追加一行，`recovery/manifest.json` ~2.8 KiB。
- 12-24 23-39-46 的验收副本 `/tmp/dogsc-accept-20261225/屏幕 · 2026-12-24 23-39-46.arayproj` 与当前项目**逐文件同尺寸同 mtime**（1660952 KiB），是完整重复拷贝而非录制完成态，可用于「录制完成时 vs 当前」结构对比：两者结构完全一致，当前项目只多了一次 `project.json`/`project.previous.json` 的 15:29/15:34 更新。

### Top 30 大文件（相对 `~/Movies/DogSC/项目`；mtime 推断写入时机）

| # | 大小 MiB | mtime | 路径 | 推断写入时机 |
| --- | --- | --- | --- | --- |
| 1 | 1367.40 | 12-16 08:41:32 | `屏幕 · 2026-12-16 08-35-34.arayproj/media/screen-0001.mp4` | 录制停止（ fragmented-mp4 落盘，manifest `screenFileSize` 一致） |
| 2 | 996.31 | 12-24 23:46:48 | `屏幕 · 2026-12-24 23-39-46.arayproj/media/camera-0001.mov` | 录制停止 |
| 3 | 890.48 | 12-22 16:24:31 | `屏幕 · 2026-12-22 16-18-17.arayproj/media/camera-0001.mov` | 录制停止 |
| 4 | 847.26 | 12-16 08:41:30 | `屏幕 · 2026-12-16 08-35-34.arayproj/media/camera-0001.mov` | 录制停止 |
| 5 | 644.02 | 12-22 16:24:33 | `屏幕 · 2026-12-22 16-18-17.arayproj/media/screen-0001.mp4` | 录制停止 |
| 6 | 616.69 | 12-24 23:46:49 | `屏幕 · 2026-12-24 23-39-46.arayproj/media/screen-0001.mp4` | 录制停止 |
| 7 | 245.88 | 12-24 23:31:38 | `区域 · 2026-12-24 23-29-02.arayproj/media/camera-0001.mov` | 录制停止 |
| 8 | 131.78 | 12-24 23:31:38 | `区域 · 2026-12-24 23-29-02.arayproj/media/screen-0001.mp4` | 录制停止 |
| 9 | 6.36 | 12-24 23:46:48 | `.../media/microphone.m4a` | 录制停止（AAC） |
| 10 | 2.86 | 12-22 16:24:31 | `.../media/microphone.m4a` | 录制停止 |
| 11 | 2.80 | 12-22 16:43:34 | `屏幕 · 2026-12-22 16-18-17.arayproj/AI/工作区/5E5772C5.../attachments/52E2F651-pasted.png` | 编辑期 AI 粘贴附件（录制后约 19 min） |
| 12 | 2.73 | 12-16 08:41:30 | `.../media/microphone.m4a` | 录制停止 |
| 13 | 2.35 | 12-24 23:31:38 | `.../media/microphone.m4a` | 录制停止 |
| 14 | 2.24 | 12-24 23:46:49 | `屏幕 · 2026-12-24 23-39-46.arayproj/events/pointer.jsonl` | 录制停止（指针轨冻结） |
| 15 | 1.21 | 12-22 16:24:33 | `.../events/pointer.jsonl` | 录制停止 |
| 16 | 1.16 | 12-16 08:41:33 | `.../events/pointer.jsonl` | 录制停止 |
| 17 | 1.11 | 12-16 09:00:32 | `屏幕 · 2026-12-16 08-35-34.arayproj/AI/工作区/07BC5FCE.../preview-canvas-07cb9e26ad5f-7D0CE875....png` | AI `canvas_snapshot`（录制后约 19 min） |
| 18 | 1.08 | 12-22 16:36:20 | `.../preview-canvas-58e408768377-A7E966F3....png` | AI `canvas_snapshot`（录制后约 12 min） |
| 19 | 1.06 | 12-22 16:35:17 | `.../preview-canvas-66e6e30f81df-D349216D....png` | AI `canvas_snapshot` |
| 20 | 1.06 | 12-22 16:35:15 | `.../preview-canvas-66e6e30f81df-44387619....png` | AI `canvas_snapshot` |
| 21 | 1.04 | 12-22 16:34:21 | `.../preview-canvas-b73896fc4f2b-7F87E813....png` | AI `canvas_snapshot` |
| 22 | 1.02 | 12-16 09:00:36 | `.../preview-canvas-07cb9e26ad5f-42DCEE9F....png` | AI `canvas_snapshot` |
| 23 | 1.00 | 12-16 09:00:32 | `.../preview-canvas-07cb9e26ad5f-2417454E....png` | AI `canvas_snapshot` |
| 24 | 0.96 | 12-22 16:31:22 | `.../preview-canvas-f7dee2dc09b4-F8E0518D....png` | AI `canvas_snapshot` |
| 25 | 0.94 | 12-16 09:00:35 | `.../preview-canvas-07cb9e26ad5f-A2A52B8B....png` | AI `canvas_snapshot` |
| 26 | 0.93 | 12-22 16:31:22 | `.../preview-canvas-f7dee2dc09b4-2AB7B57D....png` | AI `canvas_snapshot` |
| 27 | 0.79 | 12-16 09:00:32 | `.../preview-canvas-07cb9e26ad5f-25ED2759....png` | AI `canvas_snapshot` |
| 28 | 0.77 | 12-16 09:04:47 | `.../preview-canvas-b0e6bdbc3c2c-7A5DB564....png` | AI `canvas_snapshot` |
| 29 | 0.76 | 12-22 16:34:29 | `.../preview-canvas-b73896fc4f2b-32149E68....png` | AI `canvas_snapshot` |
| 30 | 0.72 | 12-24 23:31:38 | `区域 · 2026-12-24 23-29-02.arayproj/events/pointer.jsonl` | 录制停止 |

前 8 个（全部原始录制视频）= 6.74 GiB，占 4 项目总量 7.52 GiB 的 89.6%；第 9 名之后全部 <7 MiB。

## 3. 代码写入路径（文件:行 / 函数）

| 大类 | 写入位置 | 何时生成 / 是否重复存一份 / 清理策略 |
| --- | --- | --- |
| 屏幕主视频 | `Sources/RecorderCore/ExportPolicy.swift:101` `CaptureEncodingPolicy.videoBitrate`（`min(max(像素×帧率/6, 12 Mbps), 4K 130 Mbps / 1440p 100 Mbps / 其它 65 Mbps)`）；`Sources/DogSCApp/Capture/ScreenCaptureOutput.swift:250` `init`（`AVAssetWriter` + `.mp4`/`.mov`，`movieFragmentInterval = 10s`）、`:295` 码率、`:376` `videoInput`；`Sources/DogSCApp/Capture/ScreenRecorder.swift:188,200,287,327` 启动写入；`Sources/DogSCApp/Capture/RecordingRun.swift:119-134` `primaryRecordingRelativePath` 与 `ProjectMediaReference` | 录制开始即写 working 包，停止由 `RecordingTrackFinalizer`（`Sources/DogSCApp/Capture/RecordingTrackFinalizer.swift:156` `finalize`）冻结。**单份**，无代理/无重复编码；`AVVideoMaxKeyFrameIntervalKey = frameRate`（1 秒关键帧）与禁 B 帧是为编辑器精确 seek，代价是体积 |
| 摄像头轨 | `Sources/DogSCApp/Capture/CameraRecorder.swift:701` `codec`、`:706` `bitrate`（普通摄像头固定 **20 Mbps**，iOS 设备 `像素×60×0.25` 上限 100 Mbps）、`:715` `AVAssetWriterInput`；`Sources/DogSCApp/App/AppModel.swift:646` `cameraRecorder.start(to: session.cameraRecordingURL)` | 与屏幕轨**并存两份独立视频**（不是拷贝，是不同机位/画面），`AppModel.swift:647` 对非 cameraOnly 强制 `.h264`。`RecordingSession`（`ProjectStore.swift:20`）固定 `media/camera-0001.mov` |
| 系统音频 | `Sources/DogSCApp/Capture/ScreenCaptureOutput.swift:380` `AVAssetWriterInput(outputSettings: RealtimeAACWriterSettings.stereo48k)`；`Sources/DogSCApp/Capture/NativeScreenRecording.swift:573` 独立 AAC 轨再 mux | **不单独落盘**，mux 进屏幕视频文件（manifest 只列 `screenFile`），所以音频不是独立大文件 |
| 麦克风 | `Sources/DogSCApp/Capture/MicrophoneRecorder.swift:690` `kAudioFormatMPEG4AAC`、`:721` `AVAssetWriterInput`；`Sources/DogSCApp/App/AppModel.swift:808` `startMicrophoneTrack`，`ProjectStore.swift:21` `media/microphone.m4a` | 录制期 AAC 单份，实测 2.35–6.36 MiB，占比 ≤0.62% |
| 指针事件 | `Sources/DogSCApp/Persistence/ProjectStore+PointerEvents.swift` `persist`；`Sources/DogSCApp/Capture/RecordingPointerFinalization.swift` `prepare`/`persist`（由 `AppModel.swift:998` 调用）；`ProjectStore.swift:25` `events/pointer.jsonl` | 录制停止冻结，0.72–2.24 MiB |
| 预览/代理/缩略图 | **项目内无落盘**。`Sources/DogSCApp/Editor/Timeline/EditorTimelineFilmstrip.swift:1`（`@State frames: [Int64: CGImage]` 内存）、`Sources/DogSCApp/MediaEngine/WallpaperImageLoading.swift:7` `WallpaperThumbnailDecoder`（`NSCache`）、`Sources/DogSCApp/Editor/Library/EditorMediaPresentationCache.swift:1`（内存） | 按需解码/内存缓存；`EditorThumbnailPermits.swift:5` 仅节流。**唯一项目内 PNG** 是 AI 快照：`Sources/DogSCApp/Agent/AgentBridgeServer.swift:1540`（`canvas_snapshot` 写 `preview-<view>-<revision>-<UUID>.png`）、`:2514`（`html.preview` 写 `preview-<name>-<time>.png`）、`:123` `outputFolders`、`:294` `collectWorkspaceMedia` |
| 波形 | `Sources/DogSCApp/Editor/Timeline/EditorTimelineWaveformCache.swift:11` `EditorTimelineWaveformCache`，`:35` 目录 `~/Library/Caches/cn.laogou.dogsc/Waveforms`，`:73` `store`（二进制 plist ≤6000 Double），`:121` `removeOverflowEntries`（`entryLimit = 24`），`:99` `cacheURL` 以文件路径/inode/size/mtime/range 做 SHA256 键 | **项目外**；`samples()` 命中刷新 mtime；上限 24 条 LRU。当前 `Waveforms` 2.2 MiB |
| AI 会话/素材/转写 | `Sources/DogSCApp/Agent/AgentBridgeServer.swift:99` `conversationRootURL`（`package/AI`）、`:109` `workspace(for:in:)`（`AI/工作区/<thread>/`）、`:121` `outputFolders`（`工作区/输出/<turn>/`）；`Sources/DogSCApp/Agent/AgentConversationPersistence.swift:56` `newThreadURL`（`conversations/<UUID>.json`）；`Sources/DogSCApp/Persistence/AssetLibrary.swift:109` `projectAssets`（`AI/素材`）、`:252` `writeIndex`（`.dogsc-library.json`）、`:421` `copyIntoLibrary`（`clonefile` APFS CoW 免费）、`:492` `addGenerated`、`:508` `remove`（拥有的文件进废纸篓） | 编辑/AI 包装期生成。转写（`Sources/DogSCApp/Agent/SystemTranscriber.swift:40`）与语音分析（`AgentBridgeServer.swift:984` `dogsc-speech-*.m4a`）**只在内存/临时目录**，不落项目包；`:3141` `dogsc-voice-*.m4a` 同样 `defer removeItem` |
| 导出 | `Sources/DogSCApp/Export/ExportFileTransaction.swift:24` `makeTemporaryURL`（`.dogsc-export-<UUID>.tmp.<ext>`，**成品同目录的兄弟临时文件**）、`:28` `promote`；`Sources/DogSCApp/Export/VideoExporter.swift:339-346`（`defer removeItem(at: temporaryOutputURL)`）；`Sources/DogSCApp/MediaEngine/AudioSourceCache.swift:10` `AudioWorkspace.root`（`/tmp/dogsc-audio-sources/<pid>-<UUID>`，`atexit` 删除，下次启动回收 `ESRCH` 的旧目录）、`:77` 与 `:114` 调用 `diskCache.prune()`；`Sources/DogSCApp/MediaEngine/AudioSourceDiskCache.swift:15` `applicationDirectory` → `~/Library/Caches/<bundle-id>/AudioSources-v1`，`:70` `prune(byteLimit: 512 MiB, entryLimit: 16)` | 导出成品写到**用户选的目录**（默认 `cn.laogou.dogsc.export-directory = ~/Movies/DogSC/导出`，当前仅 `.DS_Store` 8 KiB），不进项目包；临时 .tmp 完成即删。外部音频缓存为 `source.caf` PCM，`prune` 在 `AudioSourceCache` 初始化与每次 render 后调用，有 512 MiB/16 条上限 + lease 锁 |
| undo / 项目历史 | `Sources/DogSCApp/Editor/Shell/EditorStore.swift:169` `undoManager.levelsOfUndo = 80`（**纯内存 UndoManager，无磁盘历史**）；`Sources/DogSCApp/Persistence/ProjectStore.swift:289` `commitStagedProject` 每次保存把旧 `project.json` CoW 成 `project.previous.json`；`:561` `loadProject` 写 `project-v<N>-before-migration.json`；`:599` 从 `project.previous.json` 回退；`:273` `stageProject` 写 `.project-save-<UUID>.json.tmp` 后立即发布/丢弃 | 只有 1 份滚动快照 + 1 份迁移备份，各 ≤0.18 MiB；`.json.tmp` 由 `ProjectRepository.swift:218` `discardStagedProject` 兜底删除。**无 undo/快照目录、无逐版本媒体** |
| 自动保存 | `Sources/DogSCApp/Persistence/ProjectSessionPersistenceController.swift:164` `scheduleAutosave`（debounce 350 ms）、`:354` `beginAutosaveWriteIfReady`；`Sources/DogSCApp/Persistence/ProjectRepository.swift:157` `persist` / `:123` `flushAndMove`；`Sources/DogSCApp/Persistence/ProjectWorkspace.swift:59` `flush` / `:64` `move` | 只重写 `project.json`；`AppModel.swift:1029` 录制完成时先 `workspace.move()` 把 working 包移到 `~/Movies/DogSC/项目`（`ProjectStore.swift:188` `automaticSaveDestination`、`:225` `moveSession` 用 `fm.moveItem` 同卷 rename），再写 `complete` manifest |
| recovery / 临时 / 自动恢复 | `Sources/DogSCApp/App/AppModel+CaptureLifecycle.swift:351` `startRecoveryHeartbeat`（每 2s）；`Sources/DogSCApp/Persistence/RecordingRecoveryJournal.swift:25` `persist`；`ProjectStore+Catalog.swift:137` `writeRecoveryManifest`（`recovery/manifest.json`）、`appendRecordingPerformanceSample`（`recording-performance.jsonl`）；`ProjectStore.swift:654` `workingProjectsFolder` = `~/Library/Application Support/DogSC/未保存项目`；`AppModel+CaptureLifecycle.swift:857` `discardFailedPreparationSessionIfNeeded`（失败 preparation 写 `failed-to-start` 后 `ProjectPackageDisposal.moveToTrash`）；`AppModel+CaptureLifecycle.swift:651` `abandonCurrentRecording`（`.discard` 后写 `discarded` 并移到废纸篓） | 录制期心跳；完成后 manifest 常驻（2.8 KiB）+ 性能日志常驻（≤49 KiB）。当前 `未保存项目` 为空（0 B），说明无残留 working 包 |
| 老项目清理入口 | **已有**：`Sources/DogSCApp/Persistence/ProjectStore.swift:509` `collectUnusedImportedSources`（打开项目时清 `Sources/.import-*` 与不再被 `project.json`/`project.previous.json`/迁移备份引用的 `Sources/<UUID>` 目录，`ProjectOpening.swift:249` 调用，`recoveredFromPreviousRevision` 时跳过）；`AppModel+CaptureLifecycle.swift:577` `deleteCurrentProjectAndClose`（移到废纸篓 + `forgetRecentProject`）；`AppModel+ProjectCommands.swift:110` `requestCloseProject` 的「保留这次录制吗？」对话框（未编辑项目可直接移到废纸篓）；`ProjectStore+Catalog.swift:263` `recoverableProjectURLs` 提供崩溃恢复入口 | **缺**：无「老项目批量清理/归档」、无「项目内 AI 工作区预览清理」、无外部缓存上限设置界面（`AudioSourceDiskCache.prune` 已接调用点，只是上限写死不可配）、无 `RemotionOverlay` 缓存清理入口 |

## 4. 外部缓存核对（项目外占用）

| 位置 | 大小 | 内容 / 性质 |
| --- | --- | --- |
| `~/Movies/DogSC/项目` | 32.26 GiB | 23 个项目包；其中 12 个 12-16 验证项目含同一份 1433827563 B 屏录（不同 inode，非 APFS clone）合计 26.23 GiB |
| `~/Movies/DogSC/归档/2026-12-25-ARayOil-错误模板/旧worktree-demo` | 1.53 GiB | 归档的错误模板 demo 项目，含 `media/screen-0001.mp4` 与 `camera-0001.mov` 及 60+ 张 `preview-canvas-*.png` |
| `~/Movies/DogSC/导出`、`/共享素材`、`/素材库`、`/模板` | 8 KiB / 4 KiB / 4 KiB / 60 KiB | 几乎空；导出目录仅 `.DS_Store`；模板是 3 个 `.dmhtml` + 文档 |
| `~/Library/Caches/cn.laogou.dogsc` | 657 MiB | `RemotionOverlay/runtime/1.0.0` 468 MiB（其中 webpack `0.pack` 269 MB、`@rspack/binding` 41 MB、`libavcodec.dylib` 13.7 MB 等 Node 运行时）、`RemotionOverlay/output` 96.6 MiB（3 个 `.mov` 40.5/40.4/17.6 MiB + 3 张 PNG）、`AudioSources-v1` 105.9 MiB（8 份 `source.caf` PCM，最大 22.8 MB）、`Waveforms` 2.2 MiB、`Cache.db*` 2.5 MiB |
| `~/Library/Caches/com.araystudio.app` / `.dev` / `cn.laogou.dogsc.dev` | 137 MiB / 123 MiB / 80 MiB | 三个 bundle id 各一份 `AudioSources-v1`（139.9 / 122.8 / 74.7 MiB）+ `Cache.db*`；**重复缓存** |
| `~/Library/Application Support/ARay Studio` | 141 MiB | `Models/ggml-base.bin` 147951465 B（whisper base 模型）+ `Agent/skills/aray-studio` + `agent-config.json` |
| `~/Library/Application Support/DogSC` | 52 KiB | `未保存项目` 空、`bin/dogsc-mcp`、`skills/dogsc-editor` |
| `~/Library/Logs/DogSC` | 24 MiB | `AI/` 日志 24648 KiB |
| `/tmp/dogsc-accept-20261225` | 1.58 GiB | 12-24 23-39-46 项目完整验收副本（与当前项目逐文件同尺寸同 mtime） |
| `/tmp/aray-p13-evidence-projects-20261226/full30.dogscproject` | 40 MiB | 12-26 00:41 验收用 `media/screen.mp4` 41.9 MB 假项目 |
| `/tmp/dogray-p13-evidence`、`/tmp/aray-item82`、`/tmp/dogsc-p13-shots`、`/tmp/pkg` 等 | 30 / 330 / 87 / 11 MiB | 其它任务证据，非 app 自动生成缓存 |
| `/tmp/dogsc-audio-sources` | 无同名目录 | `AudioWorkspace.root` 为进程私有 `<pid>-<UUID>` 目录，`atexit` 删除；当前未发现残留 |

`RemotionOverlay` 在 `aa13fdb` 的 `Sources/` 中**无任何引用**，仅在 `docs/ai-code-broll-proposal.md:244,326,334` 被明确写为「首版不做 Remotion/Node 运行时」。因此 657 MiB 中的 565 MiB 是历史实验/其它版本残留的概率高，**不确定**是哪个版本写入的。

## 5. 安全瘦身判断与推荐

| 风险 | 可优化项 | 实测预期收益 | 影响（编辑/导出/撤销/预览） | 改动范围 | 工期 | 第一版 |
| --- | --- | --- | --- | --- | --- | --- |
| 低 | 项目内 AI 工作区预览 PNG 清理入口（`AI/工作区/*/preview-*.png`、`preview-canvas-*.png`，保留 `conversations`、`attachments`、`输出`、`AI/素材`） | 每已包装项目 19–28 MiB（0.9%–1.8%）；4 项目共 47 MiB | 仅 AI 历史截图不可回看；编辑/导出/撤销/预览不受影响。需「不确定」：AI 会话可能引用这些 PNG 路径作证据，建议只清 >N 天的无引用文件 | 新增清理服务 + `AgentBridgeServer.workspaceURL` 附近；复用 `ProjectPackageDisposal` | 0.5–1 天 | **建议** |
| 低 | 外部缓存上限/清理：把 `AudioSourceDiskCache.prune` 的 512 MiB/16 条上限做成可配置并暴露清理入口，`RemotionOverlay/output` 成品 `.mov` 加保留策略，四个 bundle id 的 `AudioSources-v1` 去重 | 现测 105.9+139.9+122.8+74.7 = 443 MiB 音频缓存 + 96.6 MiB overlay 输出 + 468 MiB runtime（若确认可删）；保守 ≥200 MiB | 首次打开/导出需重新准备 PCM（CPU/等待），不影响正确性。`prune` 已有 512 MiB/16 条 + lease 锁且已有调用点，安全；多 bundle id 缓存是历史版本各自目录，去重需谨慎 | `AudioSourceDiskCache.swift`、`AudioSourceCache.swift`；设置界面可选 | 1 天 | **建议** |
| 低 | 老项目批量清理入口（列出 `~/Movies/DogSC/项目` 各包大小、时长、最后打开时间，用户勾选移到废纸篓；复用 `deleteCurrentProjectAndClose` / `forgetRecentProject` / `collectUnusedImportedSources`） | 本机 12 个重复验证项目共 26.23 GiB；`/tmp/dogsc-accept-20261225` 1.58 GiB；归档 1.53 GiB | 不动任何单个录制媒体；只提供显式用户确认的删除。风险是误删，需 Trash 而非 `removeItem` | 新增 UI + `ProjectStore+Catalog.swift` | 1–2 天 | **建议**（收益最大且最低风险） |
| 低 | 录制编码参数可调（在设置里给 `captureCodec`/帧率/码率预设，默认不变） | 若把屏幕码率上限从 130 Mbps 降到 40 Mbps，按实测线性外推 4 项目可省约 50–70% 媒体体积（**不确定**：需实机录制 A/B 验证画质与丢帧） | 降低录屏文字锐度/细节，可能影响导出画质与精确 seek；不改已有项目 | `ExportPolicy.swift`、`ScreenCaptureOutput.swift`、`CaptureConfiguration.swift`、设置 UI | 2–3 天 + 录制验证 | 需拍板 |
| 中 | 录制完成后**可选**转码为低码率编辑代理并保留原素材（或反之） | 单项目可省数百 MiB–1.5 GiB，但会**新增一份中间文件**，与「变小」相反，除非同时删原素材 | 删原素材则导出/重新剪辑永久失去原始画质；转码耗时、耗电、可能改变帧率/时间戳导致指针轨与运镜错位 | 新增转码管线 + 媒体清单迁移，风险面大 | 5+ 天 | 不建议 |
| 中 | 摄像头轨 20 Mbps 固定码率改为按分辨率/内容自适应 | 摄像头轨占 38%–65%，按 1080p 场景降到 8–10 Mbps 可省单项目 100–500 MiB（**不确定**，需画质 A/B） | 人像/绿幕抠图边缘可能劣化（摄像头背景/抠像链路），影响 AI 包装 | `CameraRecorder.swift:706` + 测试 | 2 天 + 验证 | 需拍板 |
| 中 | 录制时只录必要轨（默认关闭摄像头/系统音频） | 摄像头轨 245–996 MiB / 项目，直接不生成 | 失去人像/画中画素材，影响主要卖点 | `CaptureConfiguration.swift` 默认值 | 0.5 天 | 不建议（产品决策） |
| 中 | `project.previous.json` / `recovery` 日志按年龄回收 | <0.25 MiB / 项目 | 损坏 `project.json` 时失去唯一回滚快照，影响恢复能力（`loadProject` 明确依赖它） | `ProjectStore.swift:289`、`:600` | 0.5 天 | 不建议（收益极小、风险不对等） |
| 高 | **对已有原始素材无损变小**（压缩/重编码/删帧） | 媒体占 98%+，账面收益最大 | HEVC/H.264 已是有损编码，二次转码必然再损失画质；改帧率/时长会破坏 `sourceStartTime`/`syncAnchors`、指针事件、自动运镜与导出时间线。**原始录屏/音频不是缓存，不可当缓存删** | 全链路 | — | **禁止** |
| 高 | 自动删除/去重项目包内媒体或跨项目硬链接 | 26.23 GiB 重复项目 | 破坏项目可移植性、`EditorMediaFileVersion`（inode/size/mtime）版本校验、导出 lease 与 Crash 恢复 | 全链路 | — | **禁止** |
| 高 | 改 `movieFragmentInterval` / 关键帧间隔 / 恢复心跳以省空间 | 分片本身不产生额外文件，收益接近 0 | 影响 `fragmented-mp4` 崩溃可恢复性与编辑器任意位置精确寻帧（1 秒关键帧设计目的） | `ScreenCaptureOutput.swift:274` | — | 不建议 |

### 明确边界

- **不可无损变小**：`media/screen-0001.mp4`、`media/camera-0001.mov`、`media/microphone.m4a`。它们是导出与编辑的唯一源，已是有损 HEVC/H.264/AAC；要变小只能转码（再损失画质/影响导出）或改录制参数（只影响新录制）。
- **可安全删/懒生成**：`AI/工作区/*/preview-*.png`（AI 快照）、`~/Library/Caches/*/AudioSources-v1`（PCM 派生缓存，有 lease 与 prune）、`Waveforms/*.plist`（≤6000 Double 派生结果，有 24 条 LRU）、`RemotionOverlay/output/*.mov` 与 `/tmp` 验收副本、`~/Library/Application Support/DogSC/未保存项目` 里的 `failed-to-start`/`discarded` 包（代码已自动移到废纸篓）、`Sources/.import-*` 残留（打开时已自动清）。
- **不是项目包内占用**：缩略图/filmstrip/波形、导出成品、`/tmp` 临时音频、AI 转写中间音频、`~/Library/Caches` 全部内容。用户对「项目文件夹大」的观感主要来自 `media/`，不是这些。

## 6. 一页结论 / 需南孚拍板

**盖茨结论**：主人反馈的「录完项目很大」不是缓存/历史/undo 泄漏，而是**设计上的双轨高码率录制**（屏幕 HEVC 60fps 最高 130 Mbps + 摄像头 H.264 1080p 20 Mbps），实测 154–393 MB/分钟，7 分钟即 1.70 GB；项目内 98%+ 是原始媒体，安全可回收项 <2%。第一版建议做「零画质风险」的三件事：老项目批量清理入口、外部缓存上限/去重、AI 工作区预览清理，合计可释放本机约 26–29 GiB（主要是 12 个重复验证项目与验收/归档副本），并对**新录制**可选提供码率预设（预计降 50–70% 体积，需画质 A/B 验证）。任何针对已有 `media/` 的转码/删除都应禁止。

**需南孚拍板**：
1. 是否接受「新录制默认码率下调」（如屏幕 130→40 Mbps 上限、摄像头 20→10 Mbps），以画质 A/B 结果为前提？这是唯一能让**单个新项目**显著变小的手段。
2. 是否允许第一版提供「老项目批量清理/归档」UI（用户勾选→移到废纸篓），以及是否把 `/tmp/dogsc-accept-20261225`、`~/Movies/DogSC/归档/.../旧worktree-demo` 这类验收副本列为可清理目标？
3. 是否允许清理 `~/Library/Caches/cn.laogou.dogsc/RemotionOverlay`（565 MiB，代码无引用、来源**不确定**）与三个重复 bundle id 的 `AudioSources-v1` 缓存？
4. 请提供 `区域 · 2026-12-26 15-22-17.arayproj` 与最新 12-26 录制项目的实际位置/是否已被删除，以便补测最新样本（当前样本最新为 12-24）。

**不确定项**：12-26 项目缺失原因；`RemotionOverlay` 缓存来源；多 bundle id `AudioSources-v1` 缓存是否仍被旧版本 App 使用；码率下调后的实际画质/丢帧与体积比例，均需实机 A/B 验证，不能由静态推断定量承诺。
