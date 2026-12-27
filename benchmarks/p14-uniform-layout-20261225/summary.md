# P1-4 多选片段统一布局 — 交付留档（2026-12-25）

## 基线与范围

- 仓库：`dogRay-studio`
- 分支：`nexsjournal/dogray-p14-layout`
- worktree：`/Users/lex/orca/workspaces/nexsjournal-dogray-p14-layout/dogsc`
- 基线：`dogray/dev-snapshot-20261225` @ `a6936c3e4a5b4b8b4f7b1dd1186fef444ff37106`
- 仅修改本 worktree；未改 main、主工作区 WIP、正式包、P0/P2；未 push/merge/发布。
- 临时 `.app` 仅构建在 `/tmp`，项目验收样本与媒体副本均在 `/tmp`，原用户项目未改。

## 实现摘要

- 新增独立统一布局面板，入口 `EditorUniformLayoutPlan` / `EditorUniformLayoutInspector`。
- 两个 scope：`所选集合` 与 `同轨全部`；`同轨` 按具体轨道行确定：
  - 主轨行、摄像头轨行
  - 具体画面层 `layerIndex`（贴图 / 动效 / 视频共享同一画面行时一起纳入）
  - 音频 `lane`
  - 缩放、3D 运镜、摄像头运动、柔化与突出、字幕各自的具体行
- 摄像头轨新增独立的 Shift/⌘ 多选集合；不改动原 overlay `multiSelection/groupSelection` 的删除与分组逻辑。
- 一次提交使用单个 `.project` interaction / `replaceProject`，保留当前 selection，一步 undo。
- 混合值显示 `—`；字段按目标共同 schema 判定，不兼容时禁用并显示原因，不向不支持的类型写字段。
- 旧主轨批量外观/样机面板与旧 `EditorGroupInspector` 保留在统一布局面板下方。
- 成组保持相对关系的整体移动/缩放（group transform）按任务要求后置，本期未做。

## 字段 schema 映射

| 字段 | 主轨 | 摄像头 | 其他已接入类型 |
| --- | --- | --- | --- |
| 边距 | `CanvasStyle.padding` | 无（禁用并说明） | 字幕 `bottomMargin` |
| 位置 X/Y | `contentPosition` | `camera.position` | 贴图/动效/视频 `position`；遮罩 `sourceRect` 中心；缩放/运镜目标 `position` |
| 尺寸 | `contentScale` | `camera.size` | 贴图/动效/视频 `width`；遮罩最长边（保持宽高比）；缩放 `scale`；3D/摄像头运动目标 `scale/size`；字幕 `fontScale` |
| 圆角 | 无样机 `cornerRadius`；有样机 `screenFrameContentCornerRadius` | `camera.roundness`（圆形/全屏禁用） | 贴图 `cornerRadius`；遮罩 `cornerRadius`；圆角矩形视频 `maskCornerRadius`；摄像头运动 `roundness` |
| 描边 | `borderWidth` | `camera.borderWidth` | 贴图 `borderWidth`；字幕 `strokeWidth` |
| 阴影 | `shadowStrength` | `camera.shadowStrength` | 贴图 `shadowOpacity` |

字段 schema 不一致（如主轨缩放 vs 摄像头大小、主轨点值圆角 vs 摄像头比例圆角、视频非圆角矩形蒙版）时，字段禁用并显示原因。

## 自动测试与构建

```text
swift test --filter EditorUniformLayoutTests
Executed 9 tests, with 0 failures (0 unexpected)

swift test
Executed 34 tests, with 3 tests skipped and 0 failures (0 unexpected)
```

覆盖：主轨/摄像头多选、所选集合与具体轨道行、画面层 `layerIndex` 与音频 `lane` 隔离、混合值 `—`、
不兼容 schema 禁用、主轨样机内容圆角、遮罩/动效/视频/字幕/缩放 schema 写入、未改字段保留、
单次统一提交一步撤销（主轨、摄像头、overlay）、selection 保留、共享 `FrameSceneEvaluator` 帧场景。
全量测试中的 3 项 skipped 为原有真实录屏环境验收（需 `DOGSC_ACCEPT_PROJECT` / `DOGSC_ACCEPT_AUDIO`）。

```text
swift build --product DogSC
Build complete!

ARAY_SIGNING_IDENTITY='9680D65DAB8C19AA6CA9ED65ABD7FFC60F648A48' \
ARAY_APP_OUTPUT='/tmp/dogray-p14-final2/ARay Studio Dev.app' \
bash build-app.sh
Built: /tmp/dogray-p14-final2/ARay Studio Dev.app
```

## 真机 UI 验收

最终 Dev 包使用临时项目 `P1-4 统一布局验收样本.arayproj`（3 段主轨 + 3 段关联摄像头）。

1. 主轨 Shift 多选两段 → 标题 `2 个主轨片段`，`所选 2 项 / 同轨全部 3 项`，具体行 `主轨 · 第 1 行`，混合值显示 `—`。
2. 切到 `同轨全部` → 统一设置后三段 JSON 核对：
   - `padding = 180`、`contentPosition = (0.5, 0.5)`、`contentScale = 2.125`
   - 有样机的两段 `screenFrameContentCornerRadius = 80`；无样机的第三段 `cornerRadius = 80`（按既有 schema 落字段）
   - 三段 original `borderWidth` / `shadowStrength` 未被覆盖
   - 三段 camera 字段保持各自原值，未发生跨 schema 泄漏
3. 摄像头 Shift 多选两段 → 标题 `2 个摄像头片段`，具体行 `摄像头轨 · 第 1 行`，边距禁用并说明无该字段。
4. 切到 `同轨全部` → 统一设置后三段 JSON 核对：
   - `camera.position = (0.5, 0.5)`、`size = 0.425`、`roundness = 0.5`、`borderWidth = 9`、`shadowStrength = 0.5`
   - canvas 字段保持原值
5. 对 `描边` 再 Increment 一次（9 → 9.18，三段同步）后按 `⌘Z`：
   - UI toast：`撤销、统一设置描边`
   - JSON 三段 `borderWidth` 回到 9，其余刚设置的 camera 字段和 canvas 字段均保留，确认一步撤销。
6. 旧主轨链路回归：Shift 多选主轨 1/2 段 → 删除后时长由 6s 变 2s 且只余第 3 段 → `⌘Z` toast `撤销、删除所选`，
   三段恢复、时长回到 6s，旧检查器正常显示。

视觉证据：

- `01-primary-selection-mixed.jpg` — 主轨所选集合、具体行、混合值
- `02-primary-track-row.jpg` — 主轨同轨全部 3 项
- `03-primary-applied.jpg` — 主轨统一设置后的面板
- `04-camera-selection-mixed.jpg` — 摄像头所选集合、边距禁用原因、混合值
- `05-camera-track-row.jpg` — 摄像头同轨全部 3 项
- `06-camera-applied.jpg` — 摄像头统一设置后的面板
- `07-camera-one-step-before-undo.jpg` — 描边单次修改后
- `08-camera-after-undo.jpg` — `⌘Z` 一步还原并显示 undo toast
- `09-primary-delete-undo-restored.jpg` — 旧主轨多选删除撤销后恢复三段

## 预览 / 导出一致性

本轮未改渲染器。预览与导出共用同一个 `FrameSceneEvaluator`：

- 预览侧 `EditorCanvasPreviewLayout` / `EditorCanvasPreviewSupport` 消费 `FrameSceneEvaluator.renderPlan`。
- 导出侧 `DirectExportPipeline` 消费同一 `FrameSceneEvaluator.renderPlan`。
- 新增 `testUniformCameraLayoutFlowsIntoSharedFrameScene` 对 1s / 3s / 5s 三帧验证统一后的 camera 位置、大小、
  圆角、描边、阴影进入同一个 `FrameScene`，并确认三段帧场景一致。

## 风险 / 限制

- 成组整体变换（保持相对关系）明确不在本期范围。
- 主轨边距与摄像头无对应字段，摄像头边距保持禁用；主轨缩放与摄像头大小仍按不同 schema 禁用混合设置。
- 音频片段没有布局字段，统一面板仅展示禁用原因并保留下方原分组操作。
- 遮罩“尺寸”按最长边等比缩放，避免复制同一边长破坏宽高比；字幕布局仅接入底部边距、字号、描边。
- 视频圆角仅对已有圆角矩形蒙版生效；非圆角蒙版禁用并提示，不擅自改蒙版形状。
- 本轮真机验证完成了预览面板/字段与共享 FrameScene 单测；未单独跑完整 6s MP4 编码端到端导出。
