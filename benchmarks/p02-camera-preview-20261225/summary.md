# P0-2 摄像头预览 / 抠像 / 白边 — 结果留档（2026-12-25）

## 基线与工作区

- 仓库：`dogRay-studio`（`/Users/lex/Code/ProjDev/dogRay-studio/dogsc`）
- 分支：`nexsjournal/dogray-p02-dev-perf`
- worktree：`/Users/lex/orca/workspaces/nexsjournal-dogray-p02-dev-perf/dogsc`
- 基线：`dogray/dev-snapshot-20261225`，已从 `010b474` fast-forward 到 `6bb419c`
  （含导出修复 `abc7e08`、测试 `6bb419c`）；未改动 main / 主工作区 WIP / 正式包，未 push/merge。
- 机器：Apple M4 Pro / 24 GB / macOS 26.6.2 (25G83) / Swift 6.4.4
- 摄像头：`Leo` 的相机（Continuity，`iPhone12,8`，external，1920×1080）
- 窗口：720×405，真实 `AVSampleBufferDisplayLayer` 预览窗口（1 个或 3 个）
- 每场景：预热 3 s + 实测 30 s；摄像头录制同时开启（H.264 `.mov`）
- 构建：`swift build -c debug --product DogSC`，基线/修复后使用相同编译参数；
  Release WMO 在当前 Swift 6.4.4 工具链报 `unable to open dependencies file .../DogSC-primary.d`，
  因此未产出 Release 包（Debug 数据对修复前后均一致可比，绝对值偏保守）。
- 临时压测 App 只组装在 `/tmp/dogray-p02-bench/`，未在 worktree/仓库生成 `.app`。

## 30 / 60 FPS 说明

摄像头格式列表中存在 1920×1080 `3.0–60.0`；修复版在请求 60 时 `activeFormat` 为
`1920x1080`（`formatFPSRanges=3.0-60.0`），`activeMin/MaxDuration=0.01667 s`，
`autoFrameRate=false`。但 Continuity 实际送入仍为 30.0 FPS，录制文件 nominal 也是 30 FPS。
MacBook Pro 内置摄像头最高 1080p 30 FPS。**本机没有可实际产出 60fps 收到帧的摄像头**，
所以 `fps60-*` 行是“请求 60、硬件链路实际 30”的结果；不能据此声称 60fps presented 达标。
单帧渲染成本与帧率无关，修复后 30fps 场景的 render p95 为 3.2–3.6 ms（预算 16.7 ms）。

## 基线（`dev-6bb419c-baseline`，`baseline/*.json`）

背景开启时，每帧在处理器队列内同步跑 Vision（accurate/960 + 清理），preview 被拖到约 4 fps。

| 场景 | received FPS | presented FPS | render p50 (ms) | render p95 (ms) | pipeline p95 (ms) | 进程 CPU | renderer drop | encoder BP |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fps30-off-1w | 30.0 | 30.0 | 0.0 | 0.0 | 0.0 | 12% | 0 | 0 |
| fps30-blur-1w | 30.0 | 4.1 | 244.3 | 250.8 | 275.3 | 95% | 0 | 0 |
| fps30-image-1w | 30.0 | 4.1 | 244.0 | 250.0 | 276.9 | 95% | 0 | 0 |
| fps30-off-3w | 30.0 | 30.0 | 0.0 | 0.0 | 0.0 | 11% | 0 | 0 |
| fps30-blur-3w | 30.0 | 3.8 | 245.1 | 252.0 | 262.0 | 89% | 0 | 0 |
| fps30-image-3w | 30.0 | 3.8 | 245.3 | 251.3 | 262.9 | 89% | 0 | 0 |
| fps60-off-1w | 30.0 | 30.0 | 0.0 | 0.0 | 0.0 | 10% | 0 | 0 |
| fps60-blur-1w | 30.0 | 3.8 | 243.2 | 251.6 | 257.9 | 88% | 0 | 0 |
| fps60-image-1w | 30.0 | 3.8 | 245.7 | 253.5 | 261.6 | 89% | 0 | 0 |
| fps60-off-3w | 30.0 | 30.0 | 0.0 | 0.0 | 0.0 | 10% | 0 | 0 |
| fps60-blur-3w | 30.0 | 3.8 | 245.1 | 253.2 | 262.9 | 89% | 0 | 0 |
| fps60-image-3w | 30.0 | 3.8 | 245.2 | 253.0 | 268.7 | 89% | 0 | 0 |

录制文件均为 30 fps；无丢帧/编码背压（瓶颈完全在预览处理器同步等 mask）。

## 修复后（`dev-6bb419c-p02-fixed`，`fixed/*.json`，带 `caffeinate`）

异步 Vision（640 balanced）+ 最多 1 in-flight + 最新 pending + generation 丢弃旧 mask；
预览每帧只读取最新已完成 matte，mask age 独立埋点。

| 场景 | received FPS | presented FPS (min–max) | render p50 (ms) | render p95 (ms) | pipeline p95 (ms) | matte age p50/p95 (ms) | 进程 CPU | renderer drop | encoder BP | skippedNotReady |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fps30-off-1w | 30.0 | 30.0–30.0 | 0.0 | 0.0 | 0.0 | — | 11% | 0 | 0 | 0 |
| fps30-blur-1w | 30.0 | 30.0–30.0 | 2.5 | 3.3 | 3.3 | 120 / 224 | 113% | 0 | 0 | 0 |
| fps30-image-1w | 30.0 | 30.0–30.0 | 2.5 | 3.2 | 3.2 | 119 / 225 | 115% | 0 | 0 | 0 |
| fps30-off-3w | 30.0 | 30.0–30.0 | 0.0 | 0.0 | 0.0 | — | 13% | 0 | 0 | 0 |
| fps30-blur-3w | 30.0 | 30.0–30.0 | 2.5 | 3.5 | 3.5 | 117 / 225 | 113% | 0 | 0 | 0 |
| fps30-image-3w | 30.0 | 30.0–30.0 | 2.6 | 3.5 | 3.6 | 117 / 225 | 115% | 0 | 0 | 0 |
| fps60-off-1w | 30.0 | 30.0–30.0 | 0.0 | 0.0 | 0.0 | — | 10% | 0 | 0 | 0 |
| fps60-blur-1w | 30.0 | 30.0–30.0 | 2.6 | 3.5 | 3.5 | 121 / 225 | 112% | 0 | 0 | 0 |
| fps60-image-1w | 30.0 | 30.0–30.0 | 2.6 | 3.6 | 3.6 | 116 / 220 | 115% | 0 | 0 | 0 |
| fps60-off-3w | 30.0 | 30.0–30.0 | 0.0 | 0.0 | 0.0 | — | 13% | 0 | 0 | 0 |
| fps60-blur-3w | 30.0 | 30.0–30.0 | 2.6 | 3.6 | 3.6 | 115 / 219 | 112% | 0 | 0 | 0 |
| fps60-image-3w | 30.0 | 30.0–30.0 | 2.6 | 3.5 | 3.6 | 120 / 226 | 115% | 0 | 0 | 0 |

- 背景开启：presented 3.8–4.1 fps → **30.0 fps**（≥收到帧率 95% 达成，实际约 100%）。
- render p95：250–253 ms → **3.2–3.6 ms**（30fps 预算 33.3 ms 达成；也低于 60fps 16.7 ms 预算）。
- 丢帧：renderer drop 0、encoder backpressure 0、system drop 0、skippedNotReady 0；录制文件 30 fps。
- 进程 CPU：背景开启 88–95% → 112–115%（约 1.12–1.15 核；异步 mask worker 持续工作，换取预览不掉帧）。
- 异步 mask 计算在 Debug 下 p50≈236 ms（`matteComputeMS`），因此 mask age p95≈225 ms；
  Release 及后续清理循环优化后会显著下降。

## 白边 / 去溢色 / 导出

- 默认：`showsRim = false`（新设置与缺字段旧 JSON 均关闭）；三档：`细 0.45%H / 中 0.8%H / 粗 1.6%H`
  （1080p 约 4.9 / 8.6 / 17.3 px）。
- matte 统一在 `CameraBackgroundRenderer.replacingBackground` 收紧 + 羽化；去溢色只在
  `matte − core` 边缘带把内部颜色向外延展并反预乘（core 腐蚀 0.5%H、扩展模糊 0.8%H），
  主体内部保持原清晰度。
- 同一 `CameraBackgroundRenderer` 被录制预览、编辑器渲染与导出的 `SharedFrameRenderer` 共用；
  导出新增 `CameraBackgroundMaskSequence.prefetch`，`mask()` 命中预取即用，未命中同步兜底。
- 视觉证据（720×405 预览参考 + 1920×1080 导出帧，来自共享合成器 + 真实 Vision mask，
  使用公有领域官方人像素材 `raw-frame.png` 固定夹具）：
  - `preview-legacy-rim-off.png` vs `preview-rim-off.png`（旧硬 mask 直接混合 vs 去溢色后）
  - `preview-rim-thin.png` / `preview-rim-medium.png` / `preview-rim-thick.png`
  - `fringe-fixture-legacy.png` vs `fringe-fixture-after-despill.png`（红人/绿房/白色 5px 溢色带夹具对比：白圈消除）
  - `export-frame-legacy-rim-off.png` / `export-frame-rim-off.png`
  - `export-frame-rim-thin.png` / `export-frame-rim-medium.png` / `export-frame-rim-thick.png`
- 实际出镜按 720p/1080p 比例一致；单元测试用红人+绿房+白色 5px 溢色带夹具给出量化：
  旧混合近白边像素 ≥4（实测 4–5），去溢色后 ≤1（实测 0–1）。

## 自动测试

```text
swift test --filter 'CameraBackground|CameraExportFrame'
Executed 10 tests, with 0 failures (0 unexpected)
```

覆盖：白边默认关/旧 JSON 兼容/三档编解码、合成夹具去白边与三档宽度递增、跨分辨率比例、
Live store 单 in-flight/最新 pending/age/generation 丢弃、导出 sequence 预取命中/重复帧复用/
未命中兜底/最新 pending、1920×1080 真实人像导出分辨率合成与三档像素变化递增。
详见 `docs/camera-preview-benchmark.md`。

## 旧分支只读比对与处置

- `nexsjournal/dogray-p02-camera-matte`（基线 `22c4f67`）未提交现场：
  M `DogSCApplicationDelegate.swift`、`CameraBeautyPreviewProcessor.swift`、`CameraPreviewWindow.swift`；
  ?? `CameraBenchmarkRunner.swift`（479 行）、`CameraPreviewPerformance.swift`（428 行）。
- 与 dev 差异：dev 已有 `showsRim`（默认开）、共实体分割、preview/export mask；
  旧 WIP 只有同步 Vision 预览 + benchmark/诊断（metrics 仅 total/dropped、无 CPU、无帧率锁定验证）。
- 已把有价值的 benchmark/诊断按 dev 代码手工移植，并补充：requested/recording 帧率、
  CPU%、mask compute/age、rawFrame 快照、rim 场景参数、取消/清理行为；
  未引入旧 WIP 的同步预览路径。旧分支无其它独有价值，建议盖茨确认后废弃（不合并）。

## 未决 / 风险

1. 真 60fps 摄像头不可得：需在有稳定 1080p60 输入的机器上补测 presented 60 FPS。
2. Release WMO 在当前 Swift 6.4.4 工具链上失败（依赖文件错误）；
   需在项目标准 Xcode 环境用 `build-app.sh` 产出 Release 包后复测 CPU 与 mask age。
3. 编辑器播放页的 `PreviewCameraBackgroundMaskStore` 仍按帧同步（本轮压测为录制页实时预览），
   若编辑器挂有摄像头抠像预览仍卡，需要同类异步化并加静止帧重绘触发。
4. 导出帧验证走共享合成器 + 导出分辨率 Vision + 预取单测/接线；未在本轮跑完整项目 `.mp4` 端到端导出。
