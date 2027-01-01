# Item 113 导出 / 录制 A/B

本目录只提供可重复采集脚本，不自动启动 App、不生成录屏或导出文件。实机 A/B 仍需等待启动信号。

## 一键运行

```bash
docs/benchmarks/item113-ab/run-ab.sh \
  --manifest /path/to/ab-inputs/manifest.json \
  --evidence /path/to/new-evidence-directory
```

`--evidence` 必须是新建或空目录。脚本只读输入目录，把 CSV、ffmpeg 日志、100% 截帧和 OCR 结果写到证据目录。先用以下命令静态检查覆盖矩阵：

```bash
docs/benchmarks/item113-ab/run-ab.sh --dry-run
```

依赖：`python3`、`ffmpeg`、`ffprobe`；`tesseract`（含 `chi_sim+eng`）和 ffmpeg 的 `libvmaf` 可选，缺失时对应列写 `unavailable`。

## 样本与轮次

- 固定同一份 20–30 秒脚本：密集小字/IDE、快速滚动、摄像头人像/发丝/背景边缘、系统音与麦克风。
- 每个方案 `run: 1..3`，统计取中位数；另录一组 5–10 分钟持续样本观察热降频和分片恢复。
- 导出先测 `old-default`（source / 60fps / H.264 / high）对 `new-hevc-standard`（source / 60fps / HEVC / standard），必须包含一个 `5120×2880` 场景。两者长边均限到 4096，输出同为 `4096×2304`；按公式估算 5K 成片约 `353.5 MB/分钟`，旧默认约 `470.8 MB/分钟`（`-24.9%`，含 AAC 192 kbps、非实测）。
- 录制再测 `original / balanced / compact`；`gop` 列单独标 `1s` / `2s`，其余设置保持完全相同，不把 2s GOP 混入 Preset。
- 强杀恢复另建 `phase: "recovery"` 运行项，分析尾部能否打开与 seek。

## manifest

路径可相对 `manifest.json` 所在目录。`path` 可以是单个导出文件，也可以是录制项目目录（脚本递归统计 `media/` 中的音视频轨）。`reference` 指向同组基线文件时，脚本计算 SSIM/VMAF。

```json
{
  "content": {
    "duration_seconds": 25,
    "timestamps_seconds": [1, 12, 24],
    "text_crop_100": "w=960:h=540:x=120:y=180",
    "face_crop_100": "w=720:h=720:x=1180:y=500",
    "expected_text": "固定脚本中的基准文字"
  },
  "runs": [
    {
      "phase": "export",
      "case": "old-default",
      "group": "baseline",
      "run": 1,
      "gop": "2s",
      "path": "exports/old-default-run1.mp4"
    },
    {
      "phase": "export",
      "case": "new-hevc-standard",
      "group": "candidate",
      "run": 1,
      "gop": "2s",
      "path": "exports/new-hevc-standard-run1.mp4",
      "reference": "exports/old-default-run1.mp4",
      "export_csv": "sidecars/export-run1.csv"
    },
    {
      "phase": "recording",
      "case": "compact",
      "group": "candidate",
      "run": 1,
      "gop": "1s",
      "path": "projects/compact-run1",
      "reference": "projects/original-run1/media/screen-0001.mp4",
      "perf_csv": "sidecars/compact-run1-perf.csv",
      "seek_csv": "sidecars/compact-run1-seek.csv",
      "sync_csv": "sidecars/compact-run1-sync.csv"
    }
  ]
}
```

`crop` 为 ffmpeg `crop=w:h:x:y` 参数，脚本不缩放截帧，保证 100% 像素检查。
若候选与参考分辨率不同，SSIM/VMAF 会把候选 Lanczos 缩到参考尺寸后再比较；100% 截帧仍只裁候选原像素，不参与缩放。5K 导出的新旧候选都应先确认已共同限到 `4096×2304`。

## 可选边车文件

- `perf_csv`：至少包含 `cpu_percent`、`rss_bytes`；脚本输出 p95 CPU 与峰值 RSS。
- `seek_csv`：可包含 `target_s,elapsed_ms`；脚本按全部行计算 UI 冷 seek p95。未提供时仍执行每目标 20 次独立 ffmpeg 进程的 CLI seek 代理。
- `export_csv`：可包含 `elapsed_ms,status,drift_ms`，用于记录 App 导出耗时、失败状态和同步漂移。
- `sync_csv`：可包含 `av_offset_ms,drift_ms`，用于录制样本的音画 offset 和漂移。

## 输出证据

- `summary.csv`：每轮总大小/分轨字节、实际码率、关键帧、丢帧/PTS、CPU/RSS、seek、导出状态、音画起点、SSIM/VMAF、恢复与 OCR。
- `files.csv`：输入目录内每个媒体文件的实际字节数。
- `streams.csv`：每个媒体的 ffprobe 分轨编码、分辨率、帧率、实际/估算码率、采样率与起始时间。
- `keyframes.csv`：每个关键帧 PTS 与间隔。
- `roi.csv` + `frames/`：小字/人像 100% 裁剪与人工可读性空列。
- `environment.txt`、`logs/`：工具版本及失败日志。

## 验收门槛（来自 Item 113 §6）

- 候选项目总大小真实下降；实际视频码率不高于目标 +10%。
- 丢帧不高于基线；p95 CPU、峰值 RSS 相对基线增长不超过 10%。
- 冷 seek p95 `≤1.2s` 且不超过基线 `+200ms`。
- 导出耗时 p95 不高于基线 `+10%`，无失败/错位。
- 成片 A/V offset `≤33ms`，30 秒内无新增漂移；强杀恢复尾部可打开可 seek。
- VMAF/SSIM 只作参考；100% 小字 OCR 与人工可读性、人像裁剪块效应由人工复核，文字不可读即不通过。
