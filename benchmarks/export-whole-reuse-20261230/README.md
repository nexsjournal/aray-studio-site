# P1-2 Prepared Video Reuse Foundation（方案 A：首版严格 allowlist）

日期：2026-12-30
基线：`809c513933afba6807e947161bcf7709ee612b2`
分支：`aray/export-whole-reuse`
范围：基础模块；未接入 UI、`VideoExporter`、`DirectExportPipeline`、Dev 或 Windows。

## 接口与实现

- `Sources/RecorderCore/PreparedVideoKey.swift`
  - `PreparedVideoKey` 的构造与 `Codable` 解码都只接受严格 64 位小写 SHA-256。
  - `PreparedVideoFingerprintBuilder.evaluate` 返回 `.eligible(fingerprint)` / `.ineligible(reason)`，不会对任意项目生成可命中键。
  - 首版采用严格 allowlist：任何 HTML、脚本、CSSOM、HTML 动效、HTML 媒体库资源直接 `.unsupportedHTML`，不再读取或解析 HTML 内容，也不保留可能给出可命中键的黑名单解析分支。
  - 明确拒绝：独立录制源、独立相机轨、Vision 相机背景、美颜；`timeline.animationClips`、`MediaAssetKind.animation`、`InsertedMedia.motionPath` 或 `overlayOrigin.animation` 也在资格校验阶段被拒绝。
  - 无 HTML、脚本、动态 CSS/字体的简单项目可以生成稳定可复用键；版本、导出设置、混音、角色/时间映射、录制源文件版本、画布、相机、动效、字幕、光标、资源版本任一变化都会 miss。
  - 每个文件依赖与每只字体 face 都包含内容 SHA-256；读取使用 `O_NOFOLLOW` fd，前后 `fstat`/路径身份校验，支持取消与超时。未列入当前版本化依赖清单的依赖不会获得可命中键。
  - 渲染环境包含应用/系统/可执行文件、字体目录、系统字体族表、bundle 内字体、光标、相机背景、CodeVideoStickers 与 `Assets.car` 的内容版本。
  - 字体资格与渲染共用 `PreparedVideoFontResolver.resolve`：必须显式指定非泛型 family，解析到确定的静态字体文件，非隐藏、非可变字体，并且实际文本的每一个 UTF-16 字符都能在该字体中取到字形；缺字可能导致系统 cascade fallback 时直接 `.fontUnavailable`。
  - 首版允许：内置的 5 个静态字体（HarmonyOS Sans SC Regular/Bold、Alibaba PuHuiTi 3.0 55/65/75）以及位于当前用户 `~/Library/Fonts` 的静态用户字体；系统字体目录、`/Library/Fonts`、泛型 family、system design、隐藏字体、可变字体和无法读取/版本化的字体均 ineligible。
- `Sources/RecorderCore/PreparedVideoFontResolver.swift`
  - 字幕与指纹共用同一 Core Text 选择逻辑，保留显式 family、`.semibold`、system/rounded/serif/monospaced design 的选择规则。
  - 新增 `PreparedVideoGlyphCoverage`，用 `CTFontGetGlyphsForCharacters` 检查实际渲染文本的全部 UTF-16 字符；缺字或调用失败即拒绝。
- `Sources/DogSCApp/Export/ExportFileTransaction.swift`
  - `stageMovie` 从同一个已打开源 fd 取 `fstat`，基于该 fd 执行 `fclonefileat` 或取消感知复制。
  - 结束校验同 fd 的 dev/inode/mode/size/mtime/ctime/nlink、路径 lstat 与 kqueue vnode 事件，覆盖同大小替换、ABA、截断/增长和原地改写。
  - 目标目录使用 fd，`fstatat(..., AT_SYMLINK_NOFOLLOW)` 拒绝符号链接、特殊文件和源目标 dev/inode 别名；`renameat` 原子发布后 fsync 目录。
  - 新增预打开目标目录 fd 入口。
  - clone/copy 每个检查点同时响应取消 latch、Vault control 与 IO deadline；克隆/复制失败、取消/超时与 ENOSPC 都清理临时项且不覆盖已有目标。
- `Sources/DogSCApp/Export/PreparedVideoVault.swift`
  - 固定 `ARayStudio/PreparedVideoVault` 命名空间；owner 强制非空稳定 ID、存在且规范的包路径。
  - root/`ARayStudio`/owner/entries/entry/staging 全程固定目录 fd、`openat`、`O_NOFOLLOW`；根或命名空间边界为符号链接时在改权限前拒绝。lease 持有已校验 movie fd 与 entry 锁，并可直接通过 fd staging。
  - 所有 key/owner/manifest 摘要严格校验；目录 `0700`、文件 `0600`、当前用户所有权校验；硬链接 movie 拒绝。
  - store 在 owner 互斥内完成 quota reservation 后释放锁再复制，staging 全程使用已持有的目录 fd，不再按路径重开；复制期间持续校验 staging 目录项仍指向同一 inode，失败/取消/超时回滚。
  - cleanup 先尝试 entry 独占锁再读 manifest/哈希；只有确证损坏才删除，超时/取消/读取失败保留条目且不让配额淘汰误删。

## 夹具与 golden

- 源快照：`Tests/Fixtures/PreparedVideo/synth-mixed-60s-retime.project.json`
- 原快照包含独立相机轨、Vision 背景、美颜与 HTML 动效，测试断言它必须先被资格校验拒绝；golden 使用从同一真实模型快照派生的无状态、无 HTML 简单项目：清空 `additionalSources`、`detachedCameraClips`、`animationClips` 与动画媒体资源，保留真实时间线、字幕、音频，重置相机状态化设置。
- 简单项目确定性参数：依赖清单 v1、8 个文件依赖、1 个字体请求、固定渲染环境。
- Golden digest：`222f444ae0d5dcfa968ed1ce9feaf09789e5fd1ff2f435a1ab1c7d2fb01ab68d`
- 真实字体夹具：测试注册仓库 `Resources/Fonts` 中的 5 个静态字体，覆盖真实 Core Text family/weight 选择、字体文件内容版本、汉字/拉丁字形正向覆盖与 emoji 缺字拒绝。
- HTML 探针：测试实际写入含 `var d=document`、`document.fonts.ready.then`、`sheet.insertRule`、`style.textContent` 的 `.html` 文件，断言 builder 在读取/哈希内容之前返回 `.unsupportedHTML`。

## 验证

定向测试：

```bash
swift test --filter 'PreparedVideoKeyTests|ExportMovieStagingTests|PreparedVideoVaultTests|PreparedVideoFontResolverTests'
```

结果：58 tests，0 failures（23 prepared key + 11 staging + 23 vault + 1 shared font resolver）。

完整测试：

```bash
swift test
```

结果：188 tests，0 failures（RecorderCore 55 + DogSCApp 133）。

日志留档：
`/Users/lex/orca/evidence/aray-export-whole-reuse-allowlist-20261230/`

## 已知风险

- 所有素材与缓存 movie 做内容 SHA-256，二导和 store 的 I/O 成本高于 `stat` 版本；API 已提供取消/超时，接入时仍需实测大文件预算。
- 首版严格 allowlist 会主动放弃所有 HTML/脚本动效、动画轨道、独立录制源、独立相机轨、Vision 背景与美颜；可复用范围小于全部真实工程。
- font family/weight/design 的最终选择依赖当前进程的 Core Text 字体目录；用户安装的 `~/Library/Fonts` 字体文件被纳入 face 内容版本，更新、移除或改变优先级会 miss 或 ineligible。`/Library/Fonts` 与系统字体目录不进入首版可复用范围。
- 可变字体通过 `CTFontCopyVariationAxes` 检测并拒绝；缺字通过字形覆盖检查拒绝。若字体内部存在 Core Text 未报告的异常，仍可能无法证明确定渲染。
- bundle 资源完整性要求 Fonts、CursorStyles、CameraBackgrounds、CodeVideoStickers、Assets.car 全部存在；`build-app.sh` 当前已复制 `Resources/CodeVideoStickers`，后续改打包脚本时需保持同步。
- 未做真实外置 exFAT/SMB、掉电、内核级磁盘写满或强杀进程压力；测试分别用 fd 注入、伪 ENOSPC、无锁 staging orphan 与并发 barrier 覆盖协议至少一个分支。
- 尚未接入 `VideoExporter`，未做真实编码、解码或 A/B 画质验收。

## 下一轮接入建议

1. `EditorExportRequestBuilder` 调用 `PreparedVideoFingerprintBuilder.evaluate`；`.ineligible` 一律走常规直出，不得尝试 lookup。
2. `.eligible` 后用稳定项目 ID + 规范包路径构造 `PreparedVideoVaultOwner`；lookup 命中拿 lease，使用 `lease.stageMovie(to:finalURL,cancellation:)`，不再按路径重新打开 movie。
3. 未命中保持原直出事务，完整文件成功后 `store`；`generation` 与当前项目代次绑定，失败/取消由 Vault 回滚 reservation。
4. 接入 `PreparedVideoVaultControl` 到导出取消 latch，并配置锁/哈希超时；先在小配额灰度验证缓存 I/O 与退出清理。
5. 核对正式包资源清单与构建脚本同步；完成取消、外盘断开、磁盘满和真实解码 A/B 后逐步扩大可复用素材与字体范围。
