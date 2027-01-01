# ARay 导出提速 P1-4b：导出人脸检测/跟踪异步化（2026-12-30）

- 分支：`aray/export-face-tracking`（基线 `83ddda1`）。
- 目标：把导出路径中同步的 `CameraBeautyTracker` 人脸检测/跟踪/关键点更新移出主渲染队列，不跳帧、不降检测频率、不改美颜算法与 ARay 管线。

## 设计

1. `DirectExportPipeline` 在输入准备完成（解码 + 背景蒙版就绪）后，按呈现序号提交 `CameraBeautyFrame` 候选；导出侧 `CameraBeautyTracker(exportLookahead: true)` 用独立串行 `userInitiated` 队列提前执行 Vision。
2. 候选按序号排序、单路在途、最多 6 个排队；每个候选基于当前已提交状态生成推测状态，只有渲染线程消费到同序号/同时间/同 identity/同 extent 的帧时才提交，否则回退到同步路径并恢复安全状态。
3. 取消或已经跳过/不匹配的候选会立即出队并推进序号，避免反复预读；取消中的任务返回 nil 并沿用隔离回退。
4. `SharedFrameRenderer.cameraBeautySource` 抽出“色彩 + 背景替换”源构造，保证预读与 `renderCamera` 交给美颜阶段的输入完全一致。

## 验证

- headless 定向测试：`CameraBeautyExportLookaheadTests` 4 项 + `CameraMatteOptimizationTests` 12 项，共 16/16 通过（顺序消费 0 fallback、序号不匹配回退后可恢复、取消不空转、与同步路径逐帧几何等价）。
- `swift build` 通过。
- 1080p/4K/178s 真实 A/B 与画质对比待本机实测补齐；当前不宣称首导提速数值。
