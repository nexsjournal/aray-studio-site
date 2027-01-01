#!/usr/bin/env python3
"""Collect repeatable media metrics for the Item 113 export/recording A/B."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


VIDEO_SUFFIXES = {".mp4", ".mov", ".m4v", ".mkv"}
AUDIO_SUFFIXES = {".m4a", ".aac", ".wav"}
MEDIA_SUFFIXES = VIDEO_SUFFIXES | AUDIO_SUFFIXES


def log(message: str) -> None:
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    print(f"[{stamp}] {message}", flush=True)


def run(command: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        check=check,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def parse_float(value: Any) -> float | None:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if math.isfinite(parsed) else None


def parse_rate(value: str | None) -> float | None:
    if not value or value in {"0/0", "N/A"}:
        return None
    if "/" in value:
        numerator, denominator = value.split("/", 1)
        denominator_value = parse_float(denominator)
        if not denominator_value:
            return None
        numerator_value = parse_float(numerator)
        return (
            numerator_value / denominator_value
            if numerator_value is not None
            else None
        )
    return parse_float(value)


def ffprobe_json(path: Path) -> dict[str, Any]:
    result = run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ]
    )
    return json.loads(result.stdout)


def frame_times(path: Path, *, keyframes_only: bool) -> list[float]:
    command = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
    ]
    if keyframes_only:
        command += ["-skip_frame", "nokey"]
    command += [
        "-show_entries",
        "frame=best_effort_timestamp_time",
        "-of",
        "csv=p=0",
        str(path),
    ]
    result = run(command, check=False)
    if result.returncode != 0:
        return []
    times: list[float] = []
    for line in result.stdout.splitlines():
        value = parse_float(line.split(",", 1)[0].strip())
        if value is not None:
            times.append(value)
    return times


def time_deltas(times: list[float]) -> list[float]:
    return [b - a for a, b in zip(times, times[1:]) if b >= a]


def stream_rows(path: Path, probe: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    file_size = path.stat().st_size
    format_duration = parse_float(probe.get("format", {}).get("duration"))
    for stream in probe.get("streams", []):
        stream_duration = parse_float(stream.get("duration")) or format_duration
        stream_rate = parse_float(stream.get("bit_rate"))
        if stream_rate is None and stream_duration and stream_duration > 0:
            stream_rate = file_size * 8 / stream_duration
        rows.append(
            {
                "path": str(path),
                "file_bytes": file_size,
                "file_bitrate_bps": (
                    file_size * 8 / format_duration
                    if format_duration and format_duration > 0
                    else ""
                ),
                "index": stream.get("index"),
                "type": stream.get("codec_type", ""),
                "codec": stream.get("codec_name", ""),
                "profile": stream.get("profile", ""),
                "width": stream.get("width", ""),
                "height": stream.get("height", ""),
                "pix_fmt": stream.get("pix_fmt", ""),
                "avg_frame_rate": stream.get("avg_frame_rate", ""),
                "r_frame_rate": stream.get("r_frame_rate", ""),
                "bit_rate_bps": (
                    format_value(stream_rate)
                    if stream_rate is not None
                    else ""
                ),
                "sample_rate": stream.get("sample_rate", ""),
                "channels": stream.get("channels", ""),
                "duration_s": stream.get("duration", ""),
                "start_time_s": stream.get("start_time", ""),
            }
        )
    return rows


def video_stream(probe: dict[str, Any]) -> dict[str, Any] | None:
    return next(
        (
            stream
            for stream in probe.get("streams", [])
            if stream.get("codec_type") == "video"
        ),
        None,
    )


def audio_stream(probe: dict[str, Any]) -> dict[str, Any] | None:
    return next(
        (
            stream
            for stream in probe.get("streams", [])
            if stream.get("codec_type") == "audio"
        ),
        None,
    )


def read_csv_sidecar(path: Path | None) -> list[dict[str, str]]:
    if path is None or not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as handle:
        sample = handle.read(4096)
        handle.seek(0)
        delimiter = ";" if sample.count(";") > sample.count(",") else ","
        return list(csv.DictReader(handle, delimiter=delimiter))


def sidecar_numbers(
    rows: list[dict[str, str]], names: tuple[str, ...]
) -> list[float]:
    values: list[float] = []
    for row in rows:
        for name in names:
            value = parse_float(row.get(name))
            if value is not None:
                values.append(value)
                break
    return values


def max_sidecar_number(
    rows: list[dict[str, str]], names: tuple[str, ...]
) -> float | None:
    values = sidecar_numbers(rows, names)
    return max(values) if values else None


def cli_seek_proxy(path: Path, duration: float, attempts: int) -> dict[str, Any]:
    if attempts <= 0 or duration <= 0.1:
        return {}
    results: dict[str, Any] = {}
    targets = [0.5, 5.0, 15.0]
    for target in targets:
        if target >= duration - 0.05:
            continue
        samples_ms: list[float] = []
        failures = 0
        for _ in range(attempts):
            started = time.monotonic()
            result = run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-ss",
                    f"{target:.3f}",
                    "-i",
                    str(path),
                    "-map",
                    "0:v:0",
                    "-frames:v",
                    "1",
                    "-f",
                    "null",
                    "-",
                ],
                check=False,
            )
            elapsed_ms = (time.monotonic() - started) * 1000
            if result.returncode == 0:
                samples_ms.append(elapsed_ms)
            else:
                failures += 1
        results[f"cli_seek_{target:g}s_p95_ms"] = percentile(samples_ms, 0.95)
        results[f"cli_seek_{target:g}s_failures"] = failures
    return results


def compare_quality(
    candidate: Path,
    reference: Path,
    evidence: Path,
    case_slug: str,
    run_number: int,
) -> dict[str, Any]:
    work = evidence / "tmp"
    work.mkdir(parents=True, exist_ok=True)
    ssim_log = work / f"{case_slug}-{run_number}-ssim.log"
    vmaf_log = work / f"{case_slug}-{run_number}-vmaf.json"
    metrics: dict[str, Any] = {}
    candidate_stream = video_stream(ffprobe_json(candidate)) or {}
    reference_stream = video_stream(ffprobe_json(reference)) or {}
    candidate_size = (
        candidate_stream.get("width"),
        candidate_stream.get("height"),
    )
    reference_size = (
        reference_stream.get("width"),
        reference_stream.get("height"),
    )
    resize = ""
    if reference_size[0] and reference_size[1] and candidate_size != reference_size:
        resize = (
            f"scale={reference_size[0]}:{reference_size[1]}:flags=lanczos,"
        )
    metrics["scaled_to_reference"] = bool(resize)
    candidate_filter = f"[0:v]{resize}format=yuv420p[dist]"
    reference_filter = "[1:v]format=yuv420p[ref]"

    ssim_result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-v",
            "info",
            "-i",
            str(candidate),
            "-i",
            str(reference),
            "-lavfi",
            f"{candidate_filter};{reference_filter};[dist][ref]ssim=stats_file={ssim_log}",
            "-an",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    match = re.search(r"All:([0-9.]+)", ssim_result.stderr)
    metrics["ssim"] = parse_float(match.group(1)) if match else None
    metrics["ssim_status"] = "ok" if ssim_result.returncode == 0 else "failed"
    if ssim_result.returncode != 0:
        (evidence / "logs" / f"{case_slug}-{run_number}-ssim.stderr.log").write_text(
            ssim_result.stderr, encoding="utf-8"
        )

    vmaf_result = run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostats",
            "-v",
            "error",
            "-i",
            str(candidate),
            "-i",
            str(reference),
            "-lavfi",
            f"{candidate_filter};{reference_filter};[dist][ref]libvmaf=log_fmt=json:log_path={vmaf_log}",
            "-an",
            "-f",
            "null",
            "-",
        ],
        check=False,
    )
    if vmaf_result.returncode == 0 and vmaf_log.exists():
        try:
            payload = json.loads(vmaf_log.read_text(encoding="utf-8"))
            metrics["vmaf"] = (
                payload.get("pooled_metrics", {}).get("vmaf", {}).get("mean")
            )
            metrics["vmaf_status"] = "ok"
        except (ValueError, OSError):
            metrics["vmaf_status"] = "parse_failed"
    else:
        metrics["vmaf_status"] = "unavailable"
        (evidence / "logs" / f"{case_slug}-{run_number}-vmaf.stderr.log").write_text(
            vmaf_result.stderr, encoding="utf-8"
        )
    return metrics


def levenshtein(left: str, right: str) -> int:
    if len(left) < len(right):
        left, right = right, left
    previous = list(range(len(right) + 1))
    for index, left_char in enumerate(left, start=1):
        current = [index]
        for right_index, right_char in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[right_index] + 1,
                    previous[right_index - 1] + (left_char != right_char),
                )
            )
        previous = current
    return previous[-1]


def extract_rois(
    path: Path,
    timestamps: list[float],
    crop: str | None,
    kind: str,
    evidence: Path,
    case_slug: str,
    run_number: int,
    expected_text: str,
) -> list[dict[str, Any]]:
    if not crop or not timestamps:
        return []
    folder = evidence / "frames" / case_slug / f"run-{run_number}"
    folder.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    tesseract = shutil.which("tesseract")
    for timestamp in timestamps:
        output = folder / f"{kind}-{timestamp:06.2f}s.png"
        result = run(
            [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-ss",
                f"{timestamp:.3f}",
                "-i",
                str(path),
                "-frames:v",
                "1",
                "-vf",
                f"crop={crop}",
                str(output),
            ],
            check=False,
        )
        ocr_text = ""
        ocr_accuracy: float | None = None
        if result.returncode == 0 and tesseract and kind == "text":
            ocr = run(
                [tesseract, str(output), "stdout", "-l", "chi_sim+eng"],
                check=False,
            )
            ocr_text = " ".join(ocr.stdout.split())
            if expected_text:
                distance = levenshtein(ocr_text, expected_text)
                ocr_accuracy = max(0.0, 1 - distance / max(len(expected_text), 1))
        rows.append(
            {
                "phase_case": case_slug,
                "run": run_number,
                "kind": kind,
                "timestamp_s": timestamp,
                "crop": crop,
                "frame_path": str(output) if result.returncode == 0 else "",
                "status": "ok" if result.returncode == 0 else "failed",
                "ocr_text": ocr_text,
                "ocr_accuracy": ocr_accuracy,
                "manual_readability": "",
            }
        )
    return rows


def collect_media_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    return sorted(
        candidate
        for candidate in path.rglob("*")
        if candidate.is_file() and candidate.suffix.lower() in MEDIA_SUFFIXES
    )


def file_bytes(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(
        candidate.stat().st_size
        for candidate in path.rglob("*")
        if candidate.is_file()
    )


def resolve_path(base: Path, value: Any) -> Path | None:
    if not value:
        return None
    path = Path(str(value)).expanduser()
    return path if path.is_absolute() else (base / path).resolve()


def format_value(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:.6f}".rstrip("0").rstrip(".")
    return value


SUMMARY_FIELDS = [
    "phase",
    "case",
    "group",
    "run",
    "gop",
    "notes",
    "input_path",
    "total_bytes",
    "media_bytes",
    "video_bytes",
    "audio_bytes",
    "duration_s",
    "width",
    "height",
    "codec",
    "avg_fps",
    "video_bitrate_mbps",
    "file_bitrate_mbps",
    "keyframe_count",
    "keyframe_p95_s",
    "keyframe_max_s",
    "decoded_frames",
    "expected_frames",
    "drop_ratio",
    "pts_max_gap_ms",
    "p95_cpu_percent",
    "peak_rss_bytes",
    "ui_seek_p95_ms",
    "cli_seek_0.5s_p95_ms",
    "cli_seek_5s_p95_ms",
    "cli_seek_15s_p95_ms",
    "export_elapsed_ms",
    "export_status",
    "av_start_offset_ms",
    "av_drift_ms",
    "ssim",
    "ssim_status",
    "vmaf",
    "vmaf_status",
    "recovery_tail_open",
    "recovery_tail_seek",
    "ocr_text",
    "ocr_accuracy",
    "manual_text_readability",
    "manual_face_readability",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--seek-attempts", type=int, default=20)
    parser.add_argument("--keep-temp", type=int, default=0)
    args = parser.parse_args()

    manifest_path = Path(args.manifest).expanduser().resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_base = manifest_path.parent
    evidence = Path(args.evidence).expanduser().resolve()
    for directory in [
        evidence / "logs",
        evidence / "frames",
        evidence / "tmp",
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    environment = [
        f"timestamp={dt.datetime.now().isoformat()}",
        f"platform={platform.platform()}",
        f"python={sys.version.split()[0]}",
        f"manifest={manifest_path}",
        f"ffmpeg={run(['ffmpeg', '-version']).stdout.splitlines()[0]}",
        f"ffprobe={run(['ffprobe', '-version']).stdout.splitlines()[0]}",
        f"tesseract={shutil.which('tesseract') or 'unavailable'}",
    ]
    (evidence / "environment.txt").write_text(
        "\n".join(environment) + "\n", encoding="utf-8"
    )

    content = manifest.get("content", {})
    timestamps = [
        float(value)
        for value in content.get("timestamps_seconds", [1.0, 12.0, 24.0])
    ]
    text_crop = content.get("text_crop_100")
    face_crop = content.get("face_crop_100")
    expected_text = str(content.get("expected_text", ""))
    runs = manifest.get("runs", [])
    if not isinstance(runs, list) or not runs:
        raise ValueError("manifest.runs must be a non-empty array")

    summary_path = evidence / "summary.csv"
    streams_path = evidence / "streams.csv"
    keyframes_path = evidence / "keyframes.csv"
    roi_path = evidence / "roi.csv"
    files_path = evidence / "files.csv"

    summary_handle = summary_path.open("w", newline="", encoding="utf-8")
    stream_handle = streams_path.open("w", newline="", encoding="utf-8")
    keyframe_handle = keyframes_path.open("w", newline="", encoding="utf-8")
    roi_handle = roi_path.open("w", newline="", encoding="utf-8")
    file_handle = files_path.open("w", newline="", encoding="utf-8")
    summary_writer = csv.DictWriter(summary_handle, fieldnames=SUMMARY_FIELDS)
    stream_fields = [
        "phase",
        "case",
        "run",
        "path",
        "file_bytes",
        "file_bitrate_bps",
        "index",
        "type",
        "codec",
        "profile",
        "width",
        "height",
        "pix_fmt",
        "avg_frame_rate",
        "r_frame_rate",
        "bit_rate_bps",
        "sample_rate",
        "channels",
        "duration_s",
        "start_time_s",
    ]
    stream_writer = csv.DictWriter(stream_handle, fieldnames=stream_fields)
    keyframe_fields = [
        "phase",
        "case",
        "run",
        "media",
        "keyframe_index",
        "pts_time_s",
        "interval_s",
    ]
    keyframe_writer = csv.DictWriter(keyframe_handle, fieldnames=keyframe_fields)
    roi_fields = [
        "phase_case",
        "run",
        "kind",
        "timestamp_s",
        "crop",
        "frame_path",
        "status",
        "ocr_text",
        "ocr_accuracy",
        "manual_readability",
    ]
    roi_writer = csv.DictWriter(roi_handle, fieldnames=roi_fields)
    file_writer = csv.DictWriter(
        file_handle,
        fieldnames=["phase", "case", "run", "path", "bytes", "suffix"],
    )
    summary_writer.writeheader()
    stream_writer.writeheader()
    keyframe_writer.writeheader()
    roi_writer.writeheader()
    file_writer.writeheader()

    try:
        for item in runs:
            phase = str(item["phase"])
            case = str(item["case"])
            group = str(item.get("group", ""))
            run_number = int(item["run"])
            slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", f"{phase}-{case}-{run_number}")
            input_path = resolve_path(manifest_base, item.get("path"))
            if input_path is None or not input_path.exists():
                raise FileNotFoundError(f"input path not found for {slug}: {input_path}")
            reference = resolve_path(manifest_base, item.get("reference"))
            if reference is not None and not reference.exists():
                raise FileNotFoundError(
                    f"reference path not found for {slug}: {reference}"
                )

            log(f"analyzing {slug}: {input_path}")
            media_files = collect_media_files(input_path)
            if not media_files:
                raise ValueError(f"no media files found for {slug}: {input_path}")
            total_bytes = file_bytes(input_path)
            media_bytes = sum(path.stat().st_size for path in media_files)
            video_bytes = sum(
                path.stat().st_size
                for path in media_files
                if path.suffix.lower() in VIDEO_SUFFIXES
            )
            audio_bytes = sum(
                path.stat().st_size
                for path in media_files
                if path.suffix.lower() in AUDIO_SUFFIXES
            )
            for media in media_files:
                file_writer.writerow(
                    {
                        "phase": phase,
                        "case": case,
                        "run": run_number,
                        "path": str(media),
                        "bytes": media.stat().st_size,
                        "suffix": media.suffix.lower(),
                    }
                )

            primary_video = next(
                (
                    path
                    for path in media_files
                    if path.suffix.lower() in VIDEO_SUFFIXES
                ),
                media_files[0],
            )
            probes: dict[Path, dict[str, Any]] = {}
            for media in media_files:
                media_probe = ffprobe_json(media)
                probes[media] = media_probe
                for row in stream_rows(media, media_probe):
                    stream_writer.writerow(
                        {
                            "phase": phase,
                            "case": case,
                            "run": run_number,
                            **row,
                        }
                    )
            probe = probes[primary_video]

            vstream = video_stream(probe) or {}
            astream = audio_stream(probe) or {}
            duration = (
                parse_float(probe.get("format", {}).get("duration"))
                or parse_float(vstream.get("duration"))
                or parse_float(astream.get("duration"))
                or 0.0
            )
            avg_fps = parse_rate(vstream.get("avg_frame_rate"))
            file_bitrate_mbps = (
                total_bytes * 8 / duration / 1_000_000
                if duration > 0 and input_path.is_file()
                else None
            )
            stream_bitrate = parse_float(vstream.get("bit_rate"))
            video_bitrate_mbps = (
                stream_bitrate / 1_000_000
                if stream_bitrate is not None
                else None
            )

            keyframes = frame_times(primary_video, keyframes_only=True)
            keyframe_intervals = time_deltas(keyframes)
            for index, pts in enumerate(keyframes):
                keyframe_writer.writerow(
                    {
                        "phase": phase,
                        "case": case,
                        "run": run_number,
                        "media": primary_video.name,
                        "keyframe_index": index,
                        "pts_time_s": format_value(pts),
                        "interval_s": (
                            format_value(keyframe_intervals[index - 1])
                            if index > 0
                            else ""
                        ),
                    }
                )

            all_pts = frame_times(primary_video, keyframes_only=False)
            pts_gaps = time_deltas(all_pts)
            expected_frames = (
                round(duration * avg_fps)
                if avg_fps is not None and duration > 0
                else None
            )
            drop_ratio = (
                max(expected_frames - len(all_pts), 0) / expected_frames
                if expected_frames
                else None
            )

            perf_rows = read_csv_sidecar(resolve_path(manifest_base, item.get("perf_csv")))
            cpu_values = sidecar_numbers(perf_rows, ("cpu_percent", "cpu", "p95_cpu_percent"))
            rss_values = sidecar_numbers(perf_rows, ("rss_bytes", "rss", "peak_rss_bytes"))
            seek_rows = read_csv_sidecar(resolve_path(manifest_base, item.get("seek_csv")))
            ui_seek_values = sidecar_numbers(
                seek_rows, ("elapsed_ms", "seek_ms", "ui_seek_ms")
            )
            export_rows = read_csv_sidecar(
                resolve_path(manifest_base, item.get("export_csv"))
            )
            sync_rows = read_csv_sidecar(
                resolve_path(manifest_base, item.get("sync_csv"))
            )
            media_seeks = cli_seek_proxy(primary_video, duration, args.seek_attempts)

            av_start_offset_ms = None
            video_start = parse_float(vstream.get("start_time"))
            audio_start = parse_float(astream.get("start_time"))
            if video_start is not None and audio_start is not None:
                av_start_offset_ms = (audio_start - video_start) * 1000

            quality: dict[str, Any] = {}
            if reference is not None:
                quality = compare_quality(
                    primary_video, reference, evidence, slug, run_number
                )

            recovery_open = ""
            recovery_seek = ""
            if phase == "recovery":
                tail_open = run(
                    [
                        "ffmpeg",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-sseof",
                        "-1.5",
                        "-i",
                        str(primary_video),
                        "-map",
                        "0:v:0",
                        "-frames:v",
                        "1",
                        "-f",
                        "null",
                        "-",
                    ],
                    check=False,
                )
                recovery_open = "ok" if tail_open.returncode == 0 else "failed"
                tail_seek = run(
                    [
                        "ffmpeg",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-ss",
                        f"{max(duration - 1.0, 0):.3f}",
                        "-i",
                        str(primary_video),
                        "-map",
                        "0:v:0",
                        "-frames:v",
                        "1",
                        "-f",
                        "null",
                        "-",
                    ],
                    check=False,
                )
                recovery_seek = (
                    "ok"
                    if tail_open.returncode == 0 and tail_seek.returncode == 0
                    else "failed"
                )

            roi_rows: list[dict[str, Any]] = []
            if group != "baseline" and phase in {"export", "recording"}:
                roi_rows += extract_rois(
                    primary_video,
                    timestamps,
                    face_crop,
                    "face",
                    evidence,
                    slug,
                    run_number,
                    "",
                )
                roi_rows += extract_rois(
                    primary_video,
                    timestamps,
                    text_crop,
                    "text",
                    evidence,
                    slug,
                    run_number,
                    expected_text,
                )
            for roi in roi_rows:
                roi_writer.writerow(roi)
            text_roi = next((row for row in roi_rows if row["kind"] == "text"), {})
            face_roi = next((row for row in roi_rows if row["kind"] == "face"), {})
            sync_offset = max_sidecar_number(
                sync_rows, ("av_offset_ms", "offset_ms")
            )

            summary_writer.writerow(
                {
                    "phase": phase,
                    "case": case,
                    "group": group,
                    "run": run_number,
                    "gop": item.get("gop", ""),
                    "notes": item.get("notes", ""),
                    "input_path": str(input_path),
                    "total_bytes": total_bytes,
                    "media_bytes": media_bytes,
                    "video_bytes": video_bytes,
                    "audio_bytes": audio_bytes,
                    "duration_s": format_value(duration),
                    "width": vstream.get("width", ""),
                    "height": vstream.get("height", ""),
                    "codec": vstream.get("codec_name", ""),
                    "avg_fps": format_value(avg_fps),
                    "video_bitrate_mbps": format_value(video_bitrate_mbps),
                    "file_bitrate_mbps": format_value(file_bitrate_mbps),
                    "keyframe_count": len(keyframes),
                    "keyframe_p95_s": format_value(
                        percentile(keyframe_intervals, 0.95)
                    ),
                    "keyframe_max_s": format_value(
                        max(keyframe_intervals) if keyframe_intervals else None
                    ),
                    "decoded_frames": len(all_pts),
                    "expected_frames": format_value(expected_frames),
                    "drop_ratio": format_value(drop_ratio),
                    "pts_max_gap_ms": format_value(
                        max(pts_gaps) * 1000 if pts_gaps else None
                    ),
                    "p95_cpu_percent": format_value(percentile(cpu_values, 0.95)),
                    "peak_rss_bytes": format_value(
                        max(rss_values) if rss_values else None
                    ),
                    "ui_seek_p95_ms": format_value(
                        percentile(ui_seek_values, 0.95)
                    ),
                    "cli_seek_0.5s_p95_ms": format_value(
                        media_seeks.get("cli_seek_0.5s_p95_ms")
                    ),
                    "cli_seek_5s_p95_ms": format_value(
                        media_seeks.get("cli_seek_5s_p95_ms")
                    ),
                    "cli_seek_15s_p95_ms": format_value(
                        media_seeks.get("cli_seek_15s_p95_ms")
                    ),
                    "export_elapsed_ms": format_value(
                        max_sidecar_number(export_rows, ("elapsed_ms", "export_ms"))
                    ),
                    "export_status": next(
                        (row.get("status", "") for row in export_rows if row.get("status")),
                        "",
                    ),
                    "av_start_offset_ms": format_value(
                        sync_offset
                        if sync_offset is not None
                        else av_start_offset_ms
                    ),
                    "av_drift_ms": format_value(
                        max_sidecar_number(
                            sync_rows + export_rows,
                            ("drift_ms", "av_drift_ms"),
                        )
                    ),
                    "ssim": format_value(quality.get("ssim")),
                    "ssim_status": quality.get("ssim_status", ""),
                    "vmaf": format_value(quality.get("vmaf")),
                    "vmaf_status": quality.get("vmaf_status", ""),
                    "recovery_tail_open": recovery_open,
                    "recovery_tail_seek": recovery_seek,
                    "ocr_text": text_roi.get("ocr_text", ""),
                    "ocr_accuracy": format_value(text_roi.get("ocr_accuracy")),
                    "manual_text_readability": "",
                    "manual_face_readability": "",
                }
            )
            summary_handle.flush()
            stream_handle.flush()
            keyframe_handle.flush()
            roi_handle.flush()
            file_handle.flush()
    finally:
        summary_handle.close()
        stream_handle.close()
        keyframe_handle.close()
        roi_handle.close()
        file_handle.close()
        if not args.keep_temp:
            shutil.rmtree(evidence / "tmp", ignore_errors=True)

    log(f"complete: {evidence / 'summary.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
