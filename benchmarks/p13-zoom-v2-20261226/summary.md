# P1-3 v2：去 source ghost + 绝对时间尺度 + `t=0` 固定左缘

## 基线与环境

- 分支：`nexsjournal/dogray-p13-zoom-v2`
- 基线：`c8a1ed8`
- worktree：`/Users/lex/orca/workspaces/nexsjournal-dogray-p13-zoom-v2/dogsc`
- 临时工程：`/tmp/aray-p13-evidence-projects-20261226/`
- 改后验收包由完整 `build-app.sh` 在 `/tmp` 生成（Sparkle + Apple Development 签名），启动脚本 trap 内 `lsregister -u` 并删除临时 `.app`；验收结束确认进程与目录均已清理。

## 行为

- 删除 `primarySourceGhosts`、`primarySourceGhostRect`、`sourceGhostGeometry` 及“源前 / 可恢复”文案；选中、悬停、最小缩放均不再渲染片段外虚框或覆盖层。
- 普通最小 zoom 改为绝对尺度：最大可见跨度为 5 分钟，`minimumZoom = min(1, outputDuration / 300)`；30 秒素材最小 zoom 为 `0.1`。
- 首次/默认打开：30 秒素材为 `0.5`，显示 50% 视口并保留右侧留白；未持久化 zoom 的短素材不会贴满。
- 所有普通缩放、适应、全览源、窗口/面板调宽均把 `t=0` 固定在时间轴左缘，只在右侧增加留白。只有用户主动滚动后才按播放头/光标保持当前查看位置。
- 最大 zoom 按帧率推导：最大时每帧约 `12 pt`；帧宽足够时标尺按 1 帧画次刻度，主刻度帧对齐并显示毫秒精度。
- `全览源` 是显式入口，允许低于 5 分钟常规下限，仍保持 `t=0` 左缘；源 head/tail 只保留不可见数据边界，不改 `outputDuration`。
- 双击/右键“恢复原长（完整源）”、冲突合并提示、ripple、一步 undo 与摄像头恢复入口未改。

## 调研依据

- CapCut 官方键盘/缩放说明：时间轴持续缩放至高倍率后出现帧刻度；标尺会按视口宽度切换至秒/帧等时间单位。
  - https://www.capcut.com/resource/capcut-keyboard-shortcuts
- 剪映帮助：鼠标 Shift+滚轮可按指针位置缩放；标尺随倍率切换秒、帧、分钟，帧级最细可显示约 2.5 帧，且高倍率下时间码定位到帧。
  - https://www.capcut.cn/learning/video/7174861728949435656

据此采用“普通查看上限 5 分钟（分钟级留白）+ 最大帧级 12 pt/帧”的双端约束；5 分钟是本项目可写进测试的产品常数。

## 测试

完整执行 `swift test`，结果见 `swift-test.log`：

- 55 tests executed，3 个需外部真实素材的既有验收测试按环境变量跳过，0 failures。
- `TimelineSourceRestoreTests` 共 18 项，覆盖：
  - 无 source ghost 渲染/文案契约；
  - 5 分钟绝对最小 zoom 与内容时长无关的可见跨度；
  - 默认/最小/调宽时 `t=0` 固定左缘、仅右侧留白；
  - 最大 zoom 每帧至少 12 pt、标尺帧刻度；
  - 光标/播放头锚点及左缘锚点策略；
  - 源 head/tail 恢复边界、恢复原长合并、ripple、一步 undo。

## 截图索引

- `before-trim4-min.png`：旧包最小缩放，可见“源前 +5.0s / 可恢复 +21s”虚框。
- `before-trim4-hover-edge.png`：旧包悬停 trim 边的 ghost。
- `after-trim4-default.png` / `after-trim4-selected.png` / `after-trim4-min-selected.png` / `after-trim4-hover-edge.png`：改后默认、选中、最小、悬停，无 ghost，`t=0` 左缘。
- `after-trim4-restore-context-menu.png`：右键“恢复原长（完整源）”入口仍在。
- `after-trim4-source-extent.png`：显式全览源，`t=0` 仍贴左缘，右侧留白。
- `after-30s-default.png`：30 秒默认 50% 视口、左对齐、右侧留白。
- `after-30s-min-left.png`：30 秒缩到最小（10% 视口）、左对齐、右侧留白。
- `after-30s-min-resized-window.png`：最小缩放下把窗口从 2560×1331 调为 2100×1200，`t=0` 仍贴左，留白只增长在右侧。
- `after-30s-max-frame.png`：帧级最大 zoom，标尺显示到帧级刻度。

## 风险与限制

- 按追加验收要求，普通视图不再为源 head 预留左侧可见空间；左 trim handle 仍通过拖动 translation 向负时间恢复源 head，双击/右键恢复原长是更直接的入口。
- 源 ghost 删除后，全览源只体现为缩放尺度和右侧不可见边界，不绘制源素材虚框或替身区域。
- 5 分钟上限与 12 pt/帧是当前产品常数；后续若需用户配置可集中调整 `EditorTimelineZoomPolicy`。
