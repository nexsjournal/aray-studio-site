# 审片交互（Item 182）

本文说明 06 审片交互如何消费 Item 181 的录制标记投影契约。源级文字/吸附与实例级审片状态明确分层。

## 状态边界

- `EditorStore.reviewFocus` 独立于 `selection`，记录当前审片对象、可选的
  `RecordingMarkerProjectionKey` 和精确输出时间。定位标记、候选区间或分镜不会
  改写时间线选择，因此打开或点击标记不会关闭 AI 精剪页。
- `reviewMarkerLinks` 只用 `RecordingMarkerProjectionKey` 关联标记实例与生成产物；
  `reviewArtifactDispositions` 用 `EditorReviewArtifactID` 保存“固定为待剪 / 始终保留 /
  转包装标记”。两者不是项目字段。
- `recordingMarkerProjectionStates` 以 `(markerID, segmentID)` 保存实例意图覆盖、实例范围
  覆盖与当前投影解除状态；源 `RecordingMarker` 的文字、吸附策略和基础范围不再被实例
  审片动作改写。解析和提交都核对 marker 与当前 segment。
- 默认“解除当前投影”只隐藏当前实例并移除该投影的会话关联，其他同源实例和已生成产物
  完全不变；另设独立的“删除全部 N 个实例”操作并展示影响数量。删除全部实例才移除
  项目中的 `RecordingMarker` 及其实例状态，同时保留 AI 候选、画面建议和产物处置。
  撤销和重做同时恢复实例状态、标记与会话关联。
- `EditorStore.reviewRevision` 随会影响「始终保留」保护的状态变化。`AgentTimelineAccess.revision(...,
  includingRecordingMarkers: false)` 忽略名称/备注/吸附等纯展示元数据，但跟踪保留范围、
  保护变更与时间线变化；因此普通待剪/范围覆盖不会误使全片方案过期，真实保护或时间线
  变化仍立即使方案过期。

## 双向定位与意图

- 点击时间轴顶部标记：精确落到该投影的输出时间，并在 AI 精剪页展开、滚动到重叠的待剪
  候选或画面分镜。
- 点击 AI 精剪候选或分镜：精确落到产物起点，并携带对应投影键高亮顶部标记和时间轴定位。
  显式关联优先于范围重叠，标记移出候选区间后仍可定位。候选的 0.3 秒前预览仍是单独按钮。
- AI 候选支持固定为待剪、始终保留、转包装标记和恢复自动判断。固定状态优先于会自动
  重算的清理计划，但不会扩展到其他候选或同源的其他实例。
- “转包装标记”从输出区间换算为源锚点并创建带 `review.packaging` 意图的标记；若该产物
  已有显式关联则复用关联标记，不与仅时间重叠的无关标记串改。包装标记出现在顶部标尺和
  `packagingLane`，原有 `cleanupLane` 与生成分镜仍保留。
- 标记审片卡可切换当前实例的点/范围、待剪/始终保留/包装意图，并可编辑名称/备注。
  意图与范围覆盖按 `RecordingMarkerProjectionKey` 隔离；名称/备注和首端/尾端吸附保留
  源级语义，UI 明确标注“所有实例”。名称/备注只经 `ProjectCommand` 原子写入项目，
  单次撤销，始终作为不可信数据保存，不进入提示词、工具参数、路径或自动执行授权。

## 拖动与撤销

- 点标记可拖动；范围标记可整体拖动或拖动首尾手柄。输出位移按所在片段
  `playbackRate` 换算回源时钟，并全程限制在当前实例所属片段边界内；预览和提交使用
  同一范围，不能预览裁剪后仍提交越界源范围。
- `snapPolicy` 决定首端、尾端或两端是否吸附到片段/源边界，容差为
  `TimelineMap.recordingMarkerSnapTolerance`。拖动过程只更新本地预览，结束后提交一次
  `ProjectRecordingMarkerEditing.updatingProjectionExtent` 的实例覆盖，对应一次撤销。
- 标记意图、范围覆盖、吸附和端点步进分别提交一次项目快照。涉及项目与会话关联的
  转包装、解除当前投影或删除全部实例使用同一撤销组，纯候选意图编辑也可单次撤销。

## 自动化覆盖

`Tests/DogSCAppTests/EditorReviewInteractionTests.swift` 覆盖：

- `reviewFocus` 不改变 `selection`，实例关联键彼此独立；
- 重复源 2× 回归：第二处固定待剪、改范围、解除当前投影后，第一处的状态、候选 disposition、
  范围、链接与已生成产物完全不变；
- 标记意图、点/范围、首尾吸附、名称/备注与拖动各一次撤销；
- 输出位移经变速换算、首尾吸附、范围全程约束在活动片段边界，越界提交拒绝；
- 转包装标记、当前投影解除与全部实例删除的撤销/重做、删除后产物保留、候选固定状态隔离；
- 名称/备注与普通意图编辑不使审片方案过期，始终保留保护或时间线变化会使方案过期；
- 审片 fingerprint 忽略标记元数据但跟踪时间线变化。

原生 UI 冒烟测试在测试进程用 `NSHostingView` 承载 AI 精剪页，投递本地鼠标事件验证标记
意图切换、解除当前投影和撤销；另用真实 `AppKitTextField` 输入并回车验证名称/备注经
`ProjectCommand` 单次撤销。整窗时间轴滚动、鼠标拖动手感和系统菜单仍需手工 GUI 验收。
