# dogRay-studio 导出慢 P0：定位、修复与实测

- 基线：`dogray/dev-snapshot-20261225`（worktree 实际为 `bc5f223`，含 Item 109 合入；相对 `bdc9a68` 无导出管线改动）
- 分支/worktree：`nexsjournal/dogray-export-speed` / `/Users/lex/orca/workspaces/nexsjournal-dogray-export-speed/dogsc`
- 机器：Apple M4 Pro（20 核）、24 GB 统一内存，macOS 26，Swift 6.4.4
- 真实工程：`~/Movies/DogSC/项目/屏幕 · 2026-12-22 16-18-17.arayproj` 的只读 APFS 副本 `/tmp/dogsc-export-speed-real.arayproj`（原工程未改动）。工程 2:57.7，5120×2880 HEVC 60fps 录屏，1080p30 摄像头含图片背景替换+白边+美颜，12 段 HTMLMotion（合计 77.3s）、65 条字幕、4 个 zoom、屏幕/摄像头 motion。
- 对比参数：同一副本内存覆盖为 1920×1080 / 30fps / H.264 / 高质量（`DOGSC_EXPORT_BENCHMARK_*`），取 0–20s 片段做前后同参对比；最终版本另做 0–150s（2:30）完整验证。Release（WMO）二进制 `.build/release/ARayStudio`，未重建/替换任何 `.app`。

## 结论（根因不是体积优化、编码参数或 Item 71 重试）

1. **Item 112 存储优化与 Item 113 编码参数不是回归源**：`0d2b534` 只改存储清理/Audio 缓存配置；导出 writer 的码率、profile、H.264/HEVC 参数未变；Item 113 未合入本基线。Item 71 的 WebKit 失联/重试在最终 150s 导出中为 0 次（`recycles=0`，无 retry/report_failure）。
2. **主瓶颈是摄像头效果的同步 Vision 计算**：
   - 基线 20s 同工程同参：完整工程 **72.73s（0.28× 实时）**；去掉 HTMLMotion 后仍 **66.49s**（HTMLMotion 只占 +6.24s / 8.6%）；去掉摄像头背景/美颜/调色后 **6.30s（3.17× 实时）**。即约 90% 耗时来自摄像头效果，而非 HTMLMotion/编码/IO。
   - `CameraBackgroundMaskSequence.prefetch()` 启动的 Vision 还没返回时，`mask()` 没有等待它，而是再发起一次同步 `PersonMaskSession.mask()`（还持有锁），形成每帧双跑 + 串行阻塞；同时导出使用 `.accurate` 1280 matte（实测 **32.67 ms/帧**）。
   - `SharedFrameRenderer.renderCamera` 先做背景替换（蒙版/去溢色/羽化/混合的复杂 CI 图），再把结果交给 `CameraBeautyTracker` 做人脸跟踪/关键点检测；Vision 每帧都要先栅格化整张背景替换图。基线（已修 matte 去重/balanced 后）`composite_build` 仍达 25.87s/20s（57%）。把检测改到**原始摄像头帧**后降至 5.78s。
3. **HTMLMotion 是次要瓶颈，但在 5K 下会放大**：1080p30 下实测单帧导出渲染均值约 12.8ms（p95 33ms，快照阶段占大头），基线 20s 中只增加 6.24s；通过复用 + 提前一帧预取，150s 导出中按需等待从 20.16s 降到 4.60s。工程保存的“原始素材”是 4096×2304@60fps（H.264 长边封顶），这时 HTMLMotion 快照均值约 59ms，GPU 合成也显著放大；主人若按保存设置导出会明显慢于 1080p30（见下表 5K60 观测）。

## 修复

- `Sources/DogSCApp/CameraBackgroundRenderer.swift`
  - `CameraBackgroundMaskSequence` 改为有界 FIFO 预取队列 + 最多 4 个就绪 matte 缓存；`mask()` 若该帧正在预取则等待结果，不再重复跑 Vision；锁外计算，流/代次切换会丢弃旧代结果并唤醒等待者。
  - 导出 matte 改用 `.balanced` + 1280 分析边长（与预览一致的质量档）。实测 1280 accurate 32.67ms vs balanced 11.15ms（2.9×）；5 帧真实摄像头蒙版对比：IoU **0.9960**、MAE **0.0021**、仅 0.76–0.83% 像素 alpha 差 >0.1，缩小到摄像头气泡后肉眼不可辨。
- `Sources/DogSCApp/Capture/CameraBeautyRenderer.swift` + `MediaEngine/SharedFrameRenderer.swift`
  - 新增 `CameraBeautyRenderer.prepare()`：在背景替换前、用原始摄像头帧完成 Vision 跟踪/关键点检测，得到蒙版与区域后直接复用，避免 Vision 栅格化背景替换图。不跳帧、不降检测频率、不改变美颜算法。
- `Sources/DogSCApp/Export/DirectExportPipeline.swift`
  - 摄像头 2 帧 lookahead：提前从同一 camera slice 解码后续帧、构建 CIImage 并排队 matte；主循环从缓存取帧（重试时保留 `cachedCurrentCameraFrame`，不会让 reader 回退或错帧）；`camera_matte_wait` 从约 34ms/帧降到 150s 总 0.23s。
  - 在提交当前帧 GPU 前先回收一个 in-flight 帧到 VideoToolbox，与 Vision/合成重叠。
  - 每帧为下一帧排队 HTMLMotion 预取（仅使用与正式渲染相同的量化时间/尺寸/编辑参数；不匹配时正式渲染会自行重算）。
  - 所有阶段/每帧耗时进入 `ExportPerformanceMetrics`。
- `Sources/DogSCApp/MediaEngine/HTMLMotion.swift`
  - `ExportHTMLMotionSession` 增加有界帧缓存（≤6 帧、≤96 MiB，随 session 关闭释放）与单 worker 预取队列；相同量化请求直接命中，不重复 seek/snapshot。
  - 渲染阶段计时（page/prepare/seek/snapshot/pixels）汇总进导出指标。
- `Sources/DogSCApp/Export/ExportPerformanceMetrics.swift`（新增）
  - 零逐帧日志开销的标量/分位数汇总；正常导出只打一条 OSLog notice；`DOGSC_EXPORT_METRICS_PATH` 设置时写 JSON，包含总耗时、阶段占比、每帧 p50/p95/p99、motion 阶段、camera mask 诊断、重试/回收计数、输出字节/码率。
- `Sources/DogSCApp/Export/ExportBenchmarkRunner.swift`（新增，仅环境变量触发）
  - 仿既有 `CameraBenchmarkRunner`：`DOGSC_EXPORT_BENCHMARK_PROJECT` 指向工程副本时在启动阶段跑真实导出并退出；另支持 `DOGSC_EXPORT_MASK_PROBE_CAMERA` 做 matte 配置/质量探针。正常启动不进入，不改工程、不碰 `.app`。
- `Sources/DogSCApp/Export/VideoExporter.swift`：记录 `prepare_media/audio_prepare/pipeline_init/pipeline_run/finish_promote/export_total` 与输出体积/码率，导出成功后落盘指标。
- 测试：
  - `CameraBackgroundMaskSequenceTests`：预取未完成时 `mask()` 只等待不重复 Vision；lookahead FIFO 顺序；命中与重复帧复用。
  - `HTMLMotionResourceBoundaryTests.testExportSessionCachesIdenticalQuantizedFrames`：相同量化输入命中、时间/属性/元素编辑变更失效。

## 实测（同工程、同参数）

### 20s 片段（1920×1080 / 30fps / H.264 / high）逐步归因

| 版本 | 总耗时 | 速度 | 关键阶段（20s 合计） |
| --- | ---: | ---: | --- |
| 基线（`bc5f223`） | 72.73s | 0.28× | 摄像头 Vision 双跑 + 精准 matte + 背景图上美颜；HTMLMotion 仅 +6.24s |
| 修复 1：matte 去重等待 + balanced 1280 | 45.95s | 0.44× | `composite_build` 25.87s（美颜在背景图上）、`camera_matte_wait` 4.38s、`html_motion` 2.76s、`gpu_submit` 9.42s |
| 修复 2：美颜改原始帧 + 摄像头 lookahead | 19.36s | 1.03× | `composite_build` 5.78s、`camera_matte_wait` 0.07s、`html_motion` 2.44s、`gpu_submit` 8.02s |
| 最终：+ HTMLMotion 下一帧预取 | **18.48s** | **1.08×** | `gpu_submit` 8.52s(48%)、`composite_build` 6.47s(37%)、`html_motion` 0.35s、`camera_matte_wait` 0.07s |

### 2:30（0–150s，4500 帧）最终导出

| 指标 | 数值 |
| --- | ---: |
| 总耗时 | **148.74s（2.48 分钟）**，1.01× 实时（相对主人反馈的 ~30 分钟约 12× 加速；20s 基线线性外推约 545s） |
| 每帧（process loop） | avg **32.67ms**，p50 30.18ms，p95 47.10ms，p99 68.69ms，max 288.37ms |
| 阶段占比 | `gpu_submit` 75.46s / **51.1%**；`composite_build`（原始帧美颜 Vision）49.39s / **33.5%**；`gpu_wait` 11.00s / 7.5%；`html_motion` 按需等待 4.60s / 3.1%；`decode` 3.49s / 2.4%；`camera_matte_wait` 0.23s / 0.2%；`audio_prepare` 1.02s |
| 摄像头 matte | 4479 帧预取（11.14ms Vision + 2.39ms post 均值），0 次同步兜底，21 帧复用；无重复计算 |
| HTMLMotion | 1539 次按需调用，1430 次命中预取缓存；渲染 1648 次；均值 14.58ms，p95 35.15ms；**0 retry / 0 recycle / 0 WebKit 失联** |
| 产物 | 1920×1080 30fps H.264，4500 帧，150.000s；AAC 48kHz 立体声 148kbps；**139.82 MiB**，7.82 Mbps |
| 可播放性 | `ffmpeg -v error -i ... -f null -` 退出 0（无解码错误）；`volumedetect` mean −26.6 dB / max −6.7 dB |

### 简单工程 / 纯剪辑回归

| 场景（20s，1080p30） | 基线 | 最终 |
| --- | ---: | ---: |
| 简单工程（关闭摄像头背景/美颜/调色，且无 HTMLMotion） | 6.30s（3.17×） | **5.80s（3.45×）**，未变慢 |
| 含摄像头效果/字幕/zoom、无 HTMLMotion | 66.49s（0.30×） | **17.69s（1.13×）** |
| 完整工程（+12 段 HTMLMotion 中 0–20s 活跃段） | 72.73s（0.28×） | **18.48s（1.08×）**，HTMLMotion 净增 0.79s |

### 画质/体积（20s 基线 vs 最终，同参）

- 均为 1920×1080、30fps、600 帧、20.000s；基线 16.85MB / 6.74 Mbps → 最终 16.71MB / 6.69 Mbps（−0.8%，编码码率参数未改，差异来自 matte/encoder 波动）。
- 全片 `ssim=0.998277`、`psnr=48.85 dB`（min 41.02 dB）；抽帧目视（字幕、动效、摄像头气泡/背景/白边）无可见差异。
- matte 质量：balanced 1280 vs accurate 1280 IoU 0.9960、MAE 0.0021（见 `evidence/mask-quality.txt`）。

### 关于工程保存设置（5K60）的补充观测

该真实工程 `project.json` 保存的导出设置是“原始素材 / 60fps”（输出受 H.264 4K 封顶为 4096×2304@60）。最终版本跑 0–5s（300 帧）：20.70s（0.24×），其中 `gpu_submit` 10.08s（50%）、`html_motion` 5.70s（28%，单帧 HTMLMotion 均值 59ms、p50 47.5ms、p95 118.7ms）。即 **5K60 仍是重负载场景**；若主人当时确实按保存的原始素材 5K60 导出，30 分钟反馈与该设置一致。按任务目标切到 1080p30 后，2:30 已稳定在 **2.48 分钟**。如需把 5K60 也压到接近实时，需要额外做“按显示尺寸合成/并行 WebKit 页”等更大改动，建议另立项。

## 理论下界

1080p30 每帧固定成本已收敛为：GPU 合成/编码约 16ms（`gpu_submit` 51%）+ 原始摄像头帧美颜 Vision 约 11ms（`composite_build` 33.5%）+ 解码/HTMLMotion/音频摊薄约 3–4ms ≈ **30–32ms/帧 ≈ 31–33fps**。实测 32.67ms/帧（1.01× 实时）已贴近该下界；要再明显提速只能改变 GPU 效果图或减少每帧 Vision/HTMLMotion 计算，会触及画质/行为约束。

## 复现与证据

```bash
# 只读副本（原工程不动）
cp -cR "$HOME/Movies/DogSC/项目/屏幕 · 2026-12-22 16-18-17.arayproj" /tmp/dogsc-export-speed-real.arayproj

# Release 导出基准（1080p30；0–150s）
DOGSC_EXPORT_BENCHMARK_PROJECT=/tmp/dogsc-export-speed-real.arayproj \
DOGSC_EXPORT_BENCHMARK_FPS=30 DOGSC_EXPORT_BENCHMARK_RESOLUTION=1080p \
DOGSC_EXPORT_BENCHMARK_START=0 DOGSC_EXPORT_BENCHMARK_DURATION=150 \
DOGSC_EXPORT_BENCHMARK_OUTPUT=/tmp/out.mp4 \
DOGSC_EXPORT_METRICS_PATH=/tmp/out.metrics.json \
.build/release/ARayStudio

# matte 配置/耗时探针
DOGSC_EXPORT_MASK_PROBE_CAMERA=/tmp/dogsc-export-speed-real.arayproj/media/camera-0001.mov \
.build/release/ARayStudio
```

证据目录：`docs/benchmarks/export-speed-20261226/evidence/`

- `baseline-20s-*.log` / `final-20s-*.log` / `final-150s-full.log` / `final-5s-5k60.log`：同参前后对照与分阶段日志
- `after1-20s-full.metrics.json` / `after2-20s-full.metrics.json` / `final-*.metrics.json`：阶段、分位数、matte/motion 计数
- `mask-probe-release.log` / `mask-quality.txt`：accurate vs balanced 耗时与 5 帧蒙版 IoU/MAE
- `ffprobe.txt` / `ssim-20s.txt` / `decode-check-150s.txt`：产物分辨率/帧数/码率、画质与解码校验
- 完整 `swift test`：138 tests，6 skipped（需环境变量的验收项），0 failures
