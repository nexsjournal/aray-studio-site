# ARay 导出提速 P1-4a：人物蒙版首导优化（2026-12-30）

- 分支：`aray/export-firstpass-mask`（基于 `809c513`）；不合并 `main`。
- 精确基线：`893328b`（`Sources/` 与 `809c513` 零差异，仅加入 P1-0 测量 harness 与 `.gitignore` 白名单）。
- 改动文件：`Sources/DogSCApp/CameraBackgroundRenderer.swift`、`Sources/DogSCApp/Export/DirectExportPipeline.swift`、`Tests/DogSCAppTests/CameraMatteOptimizationTests.swift`（+ 复用 P1-0 的 `ExportBaselineHarnessTests.swift`）。
- 最终 commit 绑定的 A/B、视觉、取消与测试计数证据：`/Users/lex/orca/evidence/aray-export-firstpass-mask-20261230/REPORT.md`。

## 设计

1. **蒙版移出串行 input 队列**：`DirectExportPipeline.prepareInput` 只做解码与 `renderPlan`，蒙版作为 `MaskRequest` 异步回填 `PreparedInput.mask`；`pendingInputs` 仍为 3（内存有界）。
2. **恢复单序列 Vision 语义**：`VNGeneratePersonSegmentationRequest` 是 `VNStatefulRequest`，只能由**单一** `VNSequenceRequestHandler` 在唯一串行 `maskQueue`（`.userInitiated`）上按呈现顺序推进，与旧同步路径逐字节等价；后处理（缩放、洞填充、`stabilize`、`refineBoundary`）与回调也在该队列按同一顺序执行。曾评估把后处理并行到第二队列：实测真实 178s 工程耗时 +约 6%、sys CPU +约 30s（重工程争用），4K60 也无收益，故保留单队列串行蒙版计算，仅由 input 队列有界预取解码帧（`pendingInputs=3`）。
3. **有界、取消与重置**：`outstanding` 上限 4（跨推理、后处理、回调），背压等待可被取消唤醒；复用/推理/后处理均检查 `isCancelled`，取消不回传陈旧 `lastMask`；key / extent / 时间回退 / >0.25s gap 分别重建 runner 与 processor；无效 extent（≤1）返回 nil 后可恢复。
4. **标量循环等价优化**：`stabilize` 用 SIMD8 + 标量尾循环（严格 `<0.18` / `>0.82` / `<22` 阈值与单精度舍入一致）；`fillSmallHoles` 与前景连通域过滤用按行游程 + 并查集（4 连通、边缘、大小判定一致，含 Int32 容量与尺寸守卫）；3×3 腐蚀改为两趟可分离 min（边缘 clamp，与旧布尔腐蚀逐字节一致）；采样循环改为 unsafe buffer + 行步长。
5. **评估但未采用**：输入尺寸/RoI 降采样、`.balanced`/`.fast`/`VNGenerateForegroundInstanceMaskRequest`、GPU/CPU 设备切换、跳帧或降频（质量回退或无速度收益）。

## 测试

- `CameraMatteOptimizationTests`（12 项）：标量参考逐字节对照（含 SIMD 尾循环、0.18/0.82 与 21/22 阈值边界、NaN/Inf、洞/连通域大小边界、腐蚀形状与尺寸）；流水线与旧同步 `PersonMaskSession` 逐字节一致（8 帧脚本 × 3 轮，覆盖复用、时间回退、>0.25s gap、extent/key 变化）；取消（起始/运行中/复用后）、背压突发、Vision 失败回退与恢复、无效 extent、caller 释放后在途完成。
- 完整 release 测试、构建与 A/B 实测计数见证据目录 `REPORT.md`。

## 结论

- 单序列语义恢复后，4a 可安全流水化的只剩无状态后处理与回调；首导耗时收益有限，**未达 ≥20%**。主瓶颈为 `compose.build`（导出路径 `CameraBeautyTracker` 同步人脸检测/跟踪与 Vision 争用），应进入 P1-4b，不在本轮扩围。
- 详细 A/B、视觉与剩余风险见 `REPORT.md`。
