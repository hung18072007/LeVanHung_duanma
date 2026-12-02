import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core_shared.config import get_settings


class VideoProcessingTimeoutError(TimeoutError):
    """Ném ra khi FFmpeg vượt quá thời gian xử lý cho phép."""


def resolve_ffmpeg_bin() -> str | None:
    configured = get_settings().ffmpeg_path.strip()
    if configured:
        return configured if Path(configured).exists() else None
    return shutil.which("ffmpeg")


def resolve_ffprobe_bin() -> str | None:
    configured = get_settings().ffprobe_path.strip()
    if configured:
        return configured if Path(configured).exists() else None
    return shutil.which("ffprobe")


def probe_video_metadata(file_path: Path) -> dict[str, Any] | None:
    ffprobe_bin = resolve_ffprobe_bin()
    if ffprobe_bin is None:
        return None
    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-protocol_whitelist",
        "file",
        str(file_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if res.returncode != 0:
        return None
    return dict(json.loads(res.stdout))


@dataclass(frozen=True, slots=True)
class VideoTranscodeResult:
    hls_dir: Path | None
    mp4_out: Path | None
    mp4_variants: dict[str, Path]
    thumb_out: Path | None
    variants_meta: dict[str, Any]


def transcode_video_ffmpeg(
    *,
    src_path: Path,
    work_dir: Path,
    source_height: int,
    max_height: int,
) -> VideoTranscodeResult:
    """Chạy FFmpeg an toàn với danh sách tham số, timeout và giới hạn luồng."""
    ffmpeg_bin = resolve_ffmpeg_bin()
    if ffmpeg_bin is None:
        return VideoTranscodeResult(
            hls_dir=None,
            mp4_out=None,
            mp4_variants={},
            thumb_out=None,
            variants_meta={"transcoded": False, "reason": "ffmpeg_not_installed"},
        )

    settings = get_settings()
    threads = str(max(1, settings.ffmpeg_threads))
    timeout_sec = max(30, settings.ffmpeg_timeout_seconds)
    target_h = min(source_height or 1080, max_height)

    hls_dir = work_dir / "hls"
    hls_dir.mkdir(parents=True, exist_ok=True)
    master_m3u8 = hls_dir / "master.m3u8"
    mp4_out = work_dir / "fallback.mp4"
    thumb_out = work_dir / "thumb.jpg"

    try:
        subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-threads",
                threads,
                "-protocol_whitelist",
                "file",
                "-i",
                str(src_path),
                "-frames:v",
                "1",
                "-vf",
                "scale='min(720,iw)':-2",
                str(thumb_out),
            ],
            capture_output=True,
            timeout=30,
            check=False,
        )

        mp4_res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-threads",
                threads,
                "-protocol_whitelist",
                "file",
                "-i",
                str(src_path),
                "-vf",
                f"scale=-2:'min({target_h},ih)'",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "24",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(mp4_out),
            ],
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
        if mp4_res.returncode != 0:
            return VideoTranscodeResult(
                hls_dir=None,
                mp4_out=None,
                mp4_variants={},
                thumb_out=thumb_out if thumb_out.exists() else None,
                variants_meta={"transcoded": False, "reason": "ffmpeg_mp4_failed"},
            )

        mp4_variants: dict[str, Path] = {}
        if target_h >= 720:
            low_path = work_dir / "360p.mp4"
            low_res = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-threads",
                    threads,
                    "-protocol_whitelist",
                    "file",
                    "-i",
                    str(mp4_out),
                    "-vf",
                    "scale=-2:360",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "27",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "96k",
                    "-movflags",
                    "+faststart",
                    str(low_path),
                ],
                capture_output=True,
                timeout=timeout_sec,
                check=False,
            )
            if low_res.returncode == 0 and low_path.exists():
                mp4_variants["360p"] = low_path

        hls_res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-threads",
                threads,
                "-protocol_whitelist",
                "file",
                "-i",
                str(mp4_out),
                "-c",
                "copy",
                "-hls_time",
                "2",
                "-hls_playlist_type",
                "vod",
                "-hls_segment_filename",
                str(hls_dir / "seg_%04d.ts"),
                str(master_m3u8),
            ],
            capture_output=True,
            timeout=timeout_sec,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise VideoProcessingTimeoutError("FFmpeg xử lý quá thời gian quy định.") from exc

    return VideoTranscodeResult(
        hls_dir=hls_dir if hls_res.returncode == 0 and master_m3u8.exists() else None,
        mp4_out=mp4_out if mp4_out.exists() else None,
        mp4_variants=mp4_variants,
        thumb_out=thumb_out if thumb_out.exists() else None,
        variants_meta={
            "transcoded": True,
            "height": target_h,
            "hls_ready": hls_res.returncode == 0 and master_m3u8.exists(),
            "qualities": sorted([f"{target_h}p", *mp4_variants.keys()]),
        },
    )
