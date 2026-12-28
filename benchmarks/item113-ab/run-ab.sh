#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  run-ab.sh --dry-run
  run-ab.sh --manifest <manifest.json> --evidence <new-evidence-directory> [options]

Analyze Item 113 export/recording A/B artifacts and write an independent evidence
directory containing CSV, logs, 100% crops, OCR results, SSIM/VMAF and probe output.

Options:
  --manifest <file>       JSON manifest describing cases, runs and references
  --evidence <dir>        New or empty evidence directory (never the input folder)
  --seek-attempts <n>     CLI cold-process seek repetitions per timestamp (default: 20)
  --keep-temp             Keep intermediate ffmpeg logs under <evidence>/tmp
  --dry-run               Print the required A/B matrix without reading or writing media
  -h, --help              Show this help

Exit status is non-zero for invalid arguments, missing tools, an invalid manifest,
or a required input path that does not exist.
EOF
}

DRY_RUN=0
MANIFEST=""
EVIDENCE=""
SEEK_ATTEMPTS=20
KEEP_TEMP=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --manifest)
      [[ $# -ge 2 ]] || { printf 'missing value for --manifest\n' >&2; exit 2; }
      MANIFEST="$2"
      shift 2
      ;;
    --evidence)
      [[ $# -ge 2 ]] || { printf 'missing value for --evidence\n' >&2; exit 2; }
      EVIDENCE="$2"
      shift 2
      ;;
    --seek-attempts)
      [[ $# -ge 2 ]] || { printf 'missing value for --seek-attempts\n' >&2; exit 2; }
      SEEK_ATTEMPTS="$2"
      shift 2
      ;;
    --keep-temp)
      KEEP_TEMP=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'unknown argument: %s\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

if [[ "$DRY_RUN" -eq 1 ]]; then
  cat <<'EOF'
Item 113 A/B matrix (dry-run; no media read or written):
  export-phase:
    - old-default: source / 60fps / H.264 / high (>4096 long edge capped to 4096)
    - new-hevc-standard: source / 60fps / HEVC / standard (same 4096 long-edge cap)
    - include 5K 5120x2880 and one <=4K real project; both 5K outputs are 4096x2304
    - 20-30s fixed content, x3 runs; dense small text/IDE, fast scroll, camera portrait
  recording-phase:
    - original (default), balanced, compact; x3 runs each
    - independent 1s vs 2s GOP switch with every other setting held equal
    - system audio + microphone; 20-30s sample and 5-10min sustained sample
  evidence:
    - total/per-track bytes, actual bitrate, ffprobe keyframe intervals
    - dropped frames/PTS max gap, p95 CPU, peak RSS
    - cold seek p95 at 0.5/5/15s, export time/failure/alignment
    - A/V offset and drift, force-kill recovery tail open/seek
    - SSIM/VMAF, 100% text OCR + readability, 100% portrait crop readability
Outputs: summary.csv, streams.csv, keyframes.csv, roi.csv, logs/, frames/
EOF
  exit 0
fi

[[ -n "$MANIFEST" ]] || { printf '--manifest is required unless --dry-run is used\n' >&2; exit 2; }
[[ -n "$EVIDENCE" ]] || { printf '--evidence is required unless --dry-run is used\n' >&2; exit 2; }
[[ -f "$MANIFEST" ]] || { printf 'manifest not found: %s\n' "$MANIFEST" >&2; exit 2; }
[[ "$SEEK_ATTEMPTS" =~ ^[0-9]+$ ]] || {
  printf '--seek-attempts must be a non-negative integer\n' >&2
  exit 2
}

for tool in python3 ffmpeg ffprobe; do
  command -v "$tool" >/dev/null 2>&1 || {
    printf 'required tool not found: %s\n' "$tool" >&2
    exit 127
  }
done

mkdir -p "$EVIDENCE"
if find "$EVIDENCE" -mindepth 1 -maxdepth 1 -print -quit | grep -q .; then
  printf 'evidence directory must be new or empty: %s\n' "$EVIDENCE" >&2
  exit 2
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
python3 "$SCRIPT_DIR/ab_metrics.py" \
  --manifest "$MANIFEST" \
  --evidence "$EVIDENCE" \
  --seek-attempts "$SEEK_ATTEMPTS" \
  --keep-temp "$KEEP_TEMP"
