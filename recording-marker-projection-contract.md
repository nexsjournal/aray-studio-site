# 录制标记与时间线投影契约（Item 181）

本文固定 04–05 的持久化与映射边界。06 审片 UI、07–08 建议/安全逻辑不在本契约内实现，只消费以下接口。

## 持久化：源锚点，不带时间线实例键

`RecordingMarker` 保存原始素材时钟上的定义：

- `id`、`number`、`sourceID`：兼容旧工程；`sourceID == nil` 表示主录制。
- `sourceTime`：旧字段，始终是点或多范围的起点。
- `sourceEnd`：仅范围标记写入；缺省即点标记。范围语义为半开区间 `[sourceTime, sourceEnd)`。
- `text`：可选文字；空白文字显示时回退为稳定编号，App 再按既有 `标记 %d` 文案本地化。
- `snapPolicy`：`none / leading / trailing / both`；新标记缺省 `both`，旧 JSON 缺字段时解码为 `none` 以保持旧行为。
- `intentState`：开放字符串值，内置 `authored / suggested / accepted / dismissed`；未知值原样 round-trip，供后续建议与审片流程扩展。
- `recordingMarkerProjectionStates`（项目 schema 29）：以 `(markerID, segmentID)` 为键保存实例级审片状态，可含意图覆盖、范围覆盖、文字覆盖和当前投影解除。展示与编辑始终读取投影的有效 `RecordingMarker.text`；同源复用时对某一实例改文字不会串到另一实例。源级吸附与基础几何仍保持独立。

旧 JSON 只含 `id/sourceTime/number[/sourceID]`。解码后重新编码仍只写这些旧字段；新标记字段只在偏离旧语义时写入，因此旧工程读写不增加负载、也不因吸附产生位移。schema 28 及更早项目解码时实例状态为空；schema 29 开始才能持久化按投影隔离的审片状态。范围标记被旧版应用打开时会退化为起点，不会解码失败。

## 时间线身份：`(markerID, segmentID)`

`TimelineMap.recordingMarkerProjections(for:)` 是唯一投影入口，返回 `RecordingMarkerProjection`：

- `RecordingMarkerProjectionKey(markerID:segmentID:)` 是投影稳定身份；UI 选中、跳转、吸附和后续审片状态不得只以 `markerID` 作为实例键。
- 同一源被拆分时，范围分别裁剪到各片段，每个片段拥有不同 `segmentID` 和独立投影。
- 同一源被复用时，每个 `RecordingSegment.id` 各得一个投影；第二实例不覆盖第一实例。
- 重排与变速只改变投影的 `outputRange`；范围输出长度按片段 `playbackRate` 缩放。
- 剪除或裁切后，只有与保留源区间仍相交的投影存在；撤销恢复原 `segmentID` 后，同一投影自动恢复，无需迁移或修复 marker。
- 插入其他录制源只投影该源自己的 marker；插入视频片段不接收录制 marker。

marker 本身是源级定义，编辑吸附或基础范围会更新该定义；审片意图、范围覆盖、文字覆盖和当前实例解除则存在 `recordingMarkerProjectionStates` 中，按 `(markerID, segmentID)` 隔离并只影响当前投影。单实例来源仍沿用源级文字字段；只有同源复用时才写实例文字覆盖。解析与保存同时核对 marker 和当前投影键，不能用 `markerID` 单独匹配实例。

## 边界与吸附

- 点标记在起点与结束点都可见，包括项目/源素材最末端的 `outputEnd`。
- 片段内部切点只归属后一个片段，避免同一输出时刻重复显示；不同复用实例位于不同输出时刻，全部保留。
- 范围投影只取 marker 范围与片段源范围的交集；被切点裁切的一端是裁剪，不标记为吸附。
- 吸附容差固定为 `TimelineMap.recordingMarkerSnapTolerance`（1/60 秒）。`leading` 可把起点吸附到片段/源起点，`trailing` 可把终点吸附到片段/源终点，`both` 同时启用。
- 非法范围（非有限、负值、零长度/倒序范围、超出源时长）在 `RecordingMarker` 更新、项目编辑和 `TimelineMap` 投影处抛错；项目解码时旧过滤边界仍会丢弃非法 marker，不让其进入操作。

## 编辑、导入与撤销

`ProjectRecordingMarkerEditing` 提供先验证、后返回新 `RecorderProject` 的原子操作：

- `validate`、`projections`、`projection(at:)`
- `inserting`、`replacing`、`updatingText`、`updatingExtent`、`updatingSnapPolicy`、`updatingIntentState`
- `updatingProjectionIntentState`、`updatingProjectionExtent`、`detachingProjection`
- `removing`（全部实例）

`detachingProjection` 只解除当前投影，保留其他实例与源标记；`removing`/`removingAllInstances` 是独立的“删除全部实例”操作。导入通过 `RecordingMarker.remappingSource(to:newID:)` 保留范围、文字、吸附和基础意图，同时分配新 marker ID，避免重复导入撞号。时间线编辑不写源 marker；投影由当前 `TimelineMap` 结合实例状态派生。撤销通过项目快照同时恢复时间线、标记与实例状态，因此被剪除的投影和旧实例键可原样返回。
