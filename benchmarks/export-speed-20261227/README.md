# dogRay-studio 5K60 导出慢：第二轮定位与修复

- 分支/worktree：`nexsjournal/dogray-export-speed` / `/Users/lex/orca/workspaces/nexsjournal-dogray-export-speed/dogsc`
- 基线：第一轮提交 `da126f4`（未改其他工作树、主工作树、正式包或原工程）
- 机器：Apple M4 Pro（20 核）、24 GB 统一内存，macOS 26，Swift 6.4.4
- 真实工程：`/tmp/dogsc-export-speed-real.arayproj`（原工程只读副本）；工程保存设置为“原始素材 / 60fps”，H.264 输出封顶为 4096×2304@60。
- 对比参数：同工程、同参数；5K60 取 0–5s（含开场摄像头飞入 + HTMLMotion）和 0–150s 全片，1080p30 取 0–20s。

## 根因结论

第一轮已把 1080p30 的摄像头双重 Vision 去掉；5K60 仍慢的原因不是单一编码参数，而是以下成本叠加：

1. **4K 全幅 Core Image 图过深**：4K 下 `gpu_submit`（Core Image 构图/编码）仍占约一半；屏幕窗口 chrome、阴影和摄像头边框每帧重建。屏幕与摄像头还把图层先 `composited(over: transparent)`，再整体合成到结果，产生两次额外的全幅透明混合。
2. **HTMLMotion 在 4K 下按 60fps 逐帧 `WKWebView.takeSnapshot`**：全片 3079 次真实渲染，均值 49.1ms，snapshot 合计 147.3s（双 worker 并行后约 74s 下界）；4K 整幅快照是剩余最大固定成本。预取还在 worker 未完成时重复发起同帧渲染（第一版 5s 片段 231 次真实渲染，而实际只需 152 次）。
3. **摄像头效果按 1080p 源尺寸计算，再缩成小气泡**：气泡仅占画布约 6% 面积，却在 1920×1080 上跑背景替换/去溢色/蒙版形态学/美颜，再缩小；全屏过渡时才是合理的全分辨率。
4. **摄像头人脸跟踪在主视频队列同步跑**：`composite_build` 在 5s 片段占 2.40s（11.6%），阻塞下一帧准备。
5. `DOGSC_EXPORT_MOTION_WORKERS` 实测 2 路最优（5s：11.88s；3 路 12.17s；4 路 12.05s）；4 路会争抢 GPU/内存带宽，因此默认保持 2 路，每路最多 2 页，总页上限仍为 Item 71 的 4 页。

## 修复

- `MediaEngine/CoreImageRasterLayerCache.swift`（新增）：对重复几何的展示层做有界 half-float 线性 IOSurface 栅格缓存；同一几何第二次出现才栅格化，运动/缩放几何不触发额外栅格。应用到屏幕 chrome、屏幕阴影、摄像头边框/阴影，缓存总量分别有上限，session 关闭释放。
- `MediaEngine/HTMLMotion.swift`：`ExportHTMLMotionSession` 合并同请求 in-flight 渲染；2 个受控 renderer（各自缓存 2 页）并行预取；队列上限 8、帧缓存 ≤6 帧/96 MiB；关闭时清理页面和等待者。新增并发预取/合并单测。
- `Export/ExportCameraBeautySequence.swift`（新增）：把摄像头人脸跟踪移到独立有序预取 worker；主队列只等待当前帧几何，仍使用原始帧、不降检测频率，8s 超时后走隔离 fallback。
- `MediaEngine/SharedFrameRenderer.swift`：按最终显示尺寸在背景替换/美颜前预缩小源和蒙版；全屏或显示尺寸不小于源时保持原分辨率。移除 screen/camera 的透明底中间合成；新增摄像头/屏幕阴影稳定几何缓存。
- `Export/DirectExportPipeline.swift`：`context.startTask` 移到串行后台提交队列，主视频队列继续准备下一帧；保持 3 帧环、帧序、输入 buffer 保留、30s 提交超时和关闭时全部等待。移除原同步提交阻塞。
- `CameraBackgroundRenderer.swift`：同一 camera 源重复输出时不再重复排队 matte 预取。
- `ExportPerformanceMetrics.swift`：记录新增阶段的 wall/CPU 计时；注意异步提交后 `gpu_wait` 包含等待后台 `startTask` 与 GPU 完成两段，不能与旧版 `gpu_wait` 直接相加比较。
- 测试：`swift test` **140 tests, 6 skipped, 0 failures**；覆盖 matte 去重/等待、HTMLMotion 缓存/合并/双 worker 并行/页回收/WebContent 回收（max_pages=4，after_close survivors=0）。

## 前后实测

### 5K60 0–5s（含开场动效）

| 指标 | 第一轮 `da126f4` | 本轮 |
| --- | ---: | ---: |
| 总耗时 | 20.70s（0.24×） | **12.90s（0.39×）** |
| `gpu_submit` | 10.08s | **4.76s** |
| `html_motion` 等待 | 5.70s | **3.48s** |
| `composite_build` | 2.40s | **0.18s** |
| HTMLMotion 真实渲染次数 | 231 | **152**（同帧请求合并；无重复） |
| 每帧 avg / p95 | 66.10 / 158.17ms | **39.54 / 80.47ms** |
| 产物大小 / 码率 | 32.37 MiB / 54.31 Mbps | 32.14 MiB / 53.93 Mbps |

### 5K60 2:30（0–150s，9000 帧）

| 指标 | 本轮 |
| --- | ---: |
| 总耗时 | **278.92s（4.65 分钟，0.54× 实时）** |
| 相对第一版外推 5s/0.24× ≈ 10.4 分钟 | **约 2.24× 加速** |
| 每帧 avg / p50 / p95 / p99 / max | **29.45 / 20.73 / 69.54 / 144.81 / 298.48ms** |
| 阶段耗时（可重叠） | `gpu_submit` 112.54s；`html_motion` 等待 55.86s；`composite_build` 23.19s；`decode` 2.31s；`camera_beauty_wait` 0.04s；`camera_matte_wait` 0.31s |
| 摄像头 matte | 8946 次预取完成，0 次同步 fallback；Vision avg 13.13ms + post 2.37ms |
| HTMLMotion | 3079 次真实渲染，均值 49.11ms；snapshot 合计 147.26s；0 retry / 0 recycle / 0 WebKit 失联 |
| 产物 | 4096×2304@60，H.264，9000 帧，150.000s；916.98 MiB；视频 51.12 Mbps；AAC 48kHz 立体声 148kbps |
| 可播放性 | `ffmpeg -v error -i ... -f null -` exit 0；mean −26.6 dB / max −7.1 dB |

### 1080p30 回归（0–20s）

| 指标 | 第一轮 | 本轮 |
| --- | ---: | ---: |
| 总耗时 | 18.48s（1.08×） | **10.15s（1.97×）** |
| 每帧 avg / p95 | 29.37 / 34.51ms | **15.69 / 20.10ms** |
| 产物 | 16.71 MiB / 6.69 Mbps | 15.27 MiB / 6.41 Mbps |

画质（同参，`ffmpeg ssim/psnr`）：

- 5K60 5s 对第一轮：SSIM All **0.998184**，PSNR avg **53.75 dB**（min 49.17 dB）。
- 1080p30 20s 对第一轮：SSIM All **0.998319**，PSNR avg **48.69 dB**（min 42.92 dB）。
- 1080p30 20s 对修复前原始基线：SSIM All **0.997347**，PSNR avg **45.93 dB**（min 40.08 dB）。
- 编码参数（码率公式、profile、H.264/HEVC、帧率）未改；未降低导出分辨率、帧率或 HTMLMotion 采样帧率。

## 仍未达到 3–4 分钟的原因与建议

- 2:30 当前 **4.65 分钟**，比第一版约 10.4 分钟减少约 5.75 分钟，但离严格的 4 分钟目标还差约 39s（14%）。剩余时间下界来自 4K 60fps 的 3079 次全幅 WebKit 快照（双 worker 约 74s 下界）与 9000 帧 4K Core Image/编码（`gpu_submit` 在后台队列仍消耗 112.54s CPU，主队列等待其与 GPU 共 178.52s）。
- 继续硬压到 4 分钟内需要改快照/输出路径（例如降低 HTMLMotion 快照分辨率、改变 60fps 动画采样，或引入更激进的 YUV 直出/并行渲染管线），都属于画质或稳定性取舍；本轮未采用。
- 建议交付时保留“原始素材/60fps”能力，同时在导出面板提示“4K60 为高负载档，2:30 约 4–5 分钟；1080p30 约 10 秒”；不要在代码里偷偷改默认设置。

## 证据文件

`docs/benchmarks/export-speed-20261227/evidence/`：

- `final-5s-5k60.log` / `final-5s-5k60.metrics.json`
- `final-150s-5k60.log` / `final-150s-5k60.metrics.json`
- `final-1080p20.log` / `final-1080p20.metrics.json`
- `before-seg90-5k60.*` / `final-seg90-5k60.*`（稳态 5s 片段：9.59s→6.87s）
- `workers-2-5s.log` / `workers-3-5s.log` / `workers-4-5s.log`
- `ssim-5s-5k60.txt` / `ssim-1080p20.txt`
- `ffprobe-150s.txt` / `decode-check-150s.txt` / `swift-test.txt`
- 第一轮对照：`docs/benchmarks/export-speed-20261226/evidence/final-5s-5k60.*`
