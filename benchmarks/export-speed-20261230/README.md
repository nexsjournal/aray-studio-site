# ARay 导出提速 P1-0 基线（2026-12-30）

- 分支：`aray/export-speed-p1`；基线：`af443145`（对照）→ `809c513`（同步线合入后，当前）。
- 完整报告与原始数据：`/Users/lex/orca/evidence/aray-export-speed-baseline-20261230/REPORT.md`
- 测量 harness：`Tests/DogSCAppTests/ExportBaselineHarnessTests.swift`（只测量，不改生产路径）

## 结果摘要（release 构建，Apple M4 Pro 24GB，macOS 26.6.2）

| case | 导出秒 | 有效 fps | 实时倍率 | 峰值 phys MiB |
| --- | ---: | ---: | ---: | ---: |
| 合成 60s 1080p30 ×3（809c513 中位） | 55.26 | 32.57 | 1.086× | 1145 |
| 合成 60s 1080p30 ×3（af443145 中位） | 56.13 | 32.07 | 1.069× | 1162 |
| 合成 60s 4K60（809c513） | 103.42 | 34.81 | 0.580× | 2047 |
| 合成 60s 4K60（af443145） | 107.22 | 33.58 | 0.560× | 2127 |
| 合成 60s 变速 1080p30（809c513） | 56.35 | 31.94 | 1.065× | 1170 |
| 真实 178s 1080p30（809c513） | 359.38 | 14.84 | 0.494× | 3689 |

- 取消：0.048s 结束，无输出、无临时文件残留；缺失主素材：prepare 阶段 `missingPrimaryRecording` 快速失败。

## 阶段拆解（profiling 探针构建，809c513；可重叠，不能相加）

| 阶段（秒） | 合成 1080p30 | 合成 4K60 | 真实 178s 1080p30 |
| --- | ---: | ---: | ---: |
| 总 `pipeline.run` | 55.60 | 101.76 | 393.51 |
| `matte.cameraMask`（其中 `matte.vision`） | 53.10（46.53） | 58.69（51.70） | 241.05（214.70） |
| `compose.build`（含同步人脸检测/跟踪） | 37.94 | 53.37 | 269.41 |
| `compose.startTask` | 10.85 | 29.30 | 83.10 |
| `html.animationImages` + `visualCover` | 2.59 | 10.06 | 28.97 |
| `decode.screen` + `decode.camera` | 0.16 | 0.16 | 3.91 |
| `audio.mixPrepare` | 0.26 | 0.22 | 1.16 |
| `writer.finishWriting` | 0.08 | 0.39 | 1.01 |

## 热点结论

1. 摄像头人像蒙版：`CameraBackgroundRenderer.swift` 的 `PersonMaskSession`（Vision `.accurate` + `fillInteriorHoles`/`fillSmallHoles`/`stabilize`）在 `DirectExportPipeline.prepareInput` 串行 input 队列同步执行，1080p30 合成占 53.1s/55.6s。
2. 合成阶段同步人脸检测/跟踪：`CameraBeautyTracking.swift`（导出默认 `runsDetectionAsynchronously=false`，25Hz 检测 + 每帧跟踪）在 `SharedFrameCompositor.composite` 内同步执行，真实工程 269s。
3. Core Image/Metal 提交：`compose.startTask` 10.8s / 29.3s / 83.1s，4K60 下与 compose.build 合计 82.7s 为首要瓶颈。
4. HTML 快照单 renderer、`@MainActor` 串行全幅 `takeSnapshot`（1.6s / 7.6s / 24.5s）。
5. 解码、编码 append、封装、音频混音不是主要瓶颈；当前无任何导出缓存/复用。

## 复现

```bash
cd <repo>
swift build -c release --product DogSC
swift test -c release --list-tests    # 构建 release 测试 bundle
ARAY_BENCH_GENERATE_DIR=/tmp/synth.arayproj \
  swift test -c release --filter ExportBaselineHarnessTests/testGenerateSyntheticProject
ARAY_BENCH_PROJECT=/tmp/synth.arayproj ARAY_BENCH_OUTPUT=/tmp/out.mp4 \
  ARAY_BENCH_METRICS=/tmp/metrics.json ARAY_BENCH_RES=1080p ARAY_BENCH_FPS=30 \
  swift test -c release --filter ExportBaselineHarnessTests/testExportBaseline
```

原始记录、脚本与工程见 `/Users/lex/orca/evidence/aray-export-speed-baseline-20261230/`。
