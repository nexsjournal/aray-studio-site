# 摄像头预览 / 抠像 / 白边压测与验证

本文件说明 P0-2 的可复现诊断入口与验证方法。实际结果与截图见
`docs/benchmarks/p02-camera-preview-20261225/summary.md`。

## 压测入口

`CameraBenchmarkRunner` 只在环境变量 `DOGSC_CAMERA_BENCHMARK_CONFIG`
指向 JSON 配置时启用；正常启动不会进入该路径。

```bash
# 正常开发：直接使用已安装的 Dev 包
open -a "/Applications/ARay Studio Dev.app"

# 压测：对包含 benchmark 入口的构建设置环境变量后启动
DOGSC_CAMERA_BENCHMARK_CONFIG=/path/to/config.json \
DOGSC_BENCHMARK_BUILD=dev-local \
"/Applications/ARay Studio Dev.app/Contents/MacOS/ARayStudio"
```

不要在仓库/worktree 内复制或改名 `.app`。确需临时副本时只放到 `/tmp`，
用 `trap` 清理，并执行 `lsregister -u <临时.app>`；正式包不得触碰。

### 配置字段

| 字段 | 说明 |
| --- | --- |
| `label` | 报告文件名前缀与构建标签 |
| `outputDirectory` | 每个场景一个 `<label>-<scenario.id>.json` |
| `deviceNameContains` | 摄像头名称子串（缺省 `MacBook Pro`，找不到则取第一台） |
| `resolutionWidth/Height` | 采集分辨率（本次 1920×1080） |
| `windowWidth/Height` | 预览窗口内容尺寸（本次 720×405） |
| `warmupSeconds` | 预热秒数（本次 3） |
| `measureSeconds` | 测量秒数（本次 30） |
| `rawSnapshotPath` | 可选：保存首帧未处理摄像头画面 PNG，用于导出分辨率合成对比 |
| `scenarios[].background` | `off` / `blur` / `color` / `image` |
| `scenarios[].rim` | 可选：`off` / `thin` / `medium` / `thick` |
| `scenarios[].windows` | 1…3 个真实预览窗口 |
| `scenarios[].frameRate` | 请求锁定 30/60 FPS（仅压测生效） |
| `scenarios[].record` | `true` 时同时启动摄像头录制，采集编码背压/文件帧率 |
| `scenarios[].measureSeconds` | 可选：覆盖该场景测量秒数 |

范例见
`docs/benchmarks/p02-camera-preview-20261225/benchmark-config.json`。

## 报告字段

- `receivedFPS`：`CameraBeautyPreviewProcessor.enqueue` 收到的帧率。
- `processedFPS`：处理器完成渲染并向 sink 提交的帧率。
- `processorRenderMS`：处理器队列内的单帧渲染耗时（p50/p95/max）。
- `pipelineLatencyMS`：入队到处理完成（含等待最新 pending 替换）。
- `matteComputeMS`：异步 Vision + 清理管线的单次计算耗时。
- `matteAgeMS`：渲染某一帧时所用最新 matte 的年龄（完成时刻到现在）。
- `sinks[].presentedFPS`：`AVVideoPerformanceMetrics.totalNumberOfFrames` 差值除以测量时长（`rendererTotalFrames` 为 total，`rendererDroppedFrames` 为 dropped，presented = total − dropped）。
- `sinks[].skippedNotReady`：renderer 未就绪而跳过提交的次数。
- `cameraCapture.encoderBackpressureDrops` / `systemLateDrops` / …：采集与编码丢帧。
- `processCPUPercent`：`getrusage` 用户+系统 CPU 时间 / 墙钟时间 × 100（100 = 1 个核心）。
- `recordingFileFPS` / `recordingDurationSeconds`：录制文件 nominal 帧率与时长。
- `notes`：实际 activeFormat 帧率范围、自动帧率开关、activeMin/Max 帧时长、窗口尺寸。

## 白边与去溢色实现位置

- `Sources/RecorderCore/CameraBackground.swift`
  - `CameraBackgroundSettings.showsRim` 默认 `false`（旧数据缺少该字段也解码为 `false`）。
  - `CameraRimWidth`：`细` / `中` / `粗`（高度比例 0.0045 / 0.008 / 0.016）。
- `Sources/DogSCApp/CameraBackgroundRenderer.swift`
  - `tightenedMask`：腐蚀 + 羽化。
  - `despillEdges`：只保留主体内部（core）颜色，向外延展并反预乘，仅替换边缘带，主体内部保持原清晰度。
  - `rimRingMask`：由最终 matte 扩张后减去原 matte，按档位生成白边。
  - `replacingBackground` 是录制预览、编辑器渲染与导出的共同合成入口。
- 录制页 `CameraBackgroundControls` 与编辑器 Inspector 都提供白边开关 + 细/中/粗分段。

## 导出 mask 预取

`CameraBackgroundMaskSequence.prefetch(for:key:at:)` 在导出循环拿到
`cameraImage` 后立即提交后台 Vision；`mask(for:key:at:)` 命中预取即返回，
未命中同步兜底；重复输出帧复用同一 `CIImage` 的 matte。最多 1 个 in-flight，
新请求覆盖待处理槽，`key`/尺寸/倒序时间变化会 bump generation 丢弃旧结果。

## 定向测试

```bash
swift test --filter 'CameraBackground|CameraExportFrame'

# 重新生成 1080p 导出帧与 720×405 预览参考图
DOGSC_EXPORT_FRAME_DIR="$PWD/docs/benchmarks/p02-camera-preview-20261225" \
swift test --filter CameraExportFrame
```

覆盖内容：

1. `CameraBackgroundSettingsTests`：白边默认关、旧 JSON 兼容、三档递增与编解码。
2. `CameraBackgroundRendererTests`：
   - 合成红人/绿房/白色溢色带夹具，对比旧硬 mask 直接混合 → 新去溢色消除白边；
   - 细/中/粗白边在扫描线上的可见宽度严格递增，粗档明显更宽；
   - 细/中/粗高度比例与跨分辨率一致性。
3. `LiveCameraBackgroundMaskStoreTests`：慢 mask 场景下最多 1 in-flight、
   最新 pending 覆盖旧 pending、mask age、generation reset 丢弃旧 mask。
4. `CameraBackgroundMaskSequenceTests`：预取命中、重复帧复用、未命中同步兜底、
   最新 pending 覆盖、generation 变化丢弃旧结果。
5. `CameraExportFrameTests`：在 1920×1080 人像帧上用导出分辨率 Vision mask
   跑共享合成器，验证三档改变像素数递增；可选写出导出帧/预览参考图。

## 已知环境限制

- 本机 `Leo` 的相机（Continuity，iPhone12,8）暴露 1080p 3–60 格式，
  但真实送入帧与录制文件均为 30 FPS；请求 60 的场景实际 received=30。
  因此 60 FPS 的 presented 指标无法在本机实机验证，只能确认单帧渲染 p95
  远低于 16.7 ms。
- 本轮基线/修复后均使用 `swift build -c debug --product DogSC`（同编译器参数）。
  当前 Swift 6.4.4 工具链的 Release WMO 在此工程报
  `unable to open dependencies file .../DogSC-primary.d`，未产出 Release 包；
  Debug 下的 Swift 循环（如 mask 清理）耗时偏高，Release 的 CPU 与 matte age 会更低。
