import logging
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.storage import StorageAdapter
from modules.media_pipeline.facade import MediaFacade
from modules.studio.models import EditorProject

logger = logging.getLogger(__name__)

ASPECT_DIMENSIONS: dict[str, tuple[int, int]] = {
    "9:16": (1080, 1920),
    "3:4": (1080, 1440),
    "1:1": (1080, 1080),
    "16:9": (1920, 1080),
}


def build_ffmpeg_filter_for_clip(
    *,
    width: int,
    height: int,
    speed: float,
    filter_preset: str,
) -> str:
    """Biên dịch bộ lọc scale, tốc độ (setpts) và preset màu cho từng clip."""
    vf_parts = [
        f"scale={width}:{height}:force_original_aspect_ratio=decrease",
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black",
        f"setpts=PTS/{speed}",
    ]
    if filter_preset == "obsidian":
        vf_parts.append("eq=contrast=1.12:saturation=0.88:brightness=-0.03")
    elif filter_preset == "warm_film":
        vf_parts.append("eq=contrast=1.06:saturation=1.18:brightness=0.02")
    elif filter_preset == "cyber":
        vf_parts.append("eq=contrast=1.18:saturation=1.28")
    elif filter_preset == "bw":
        vf_parts.append("hue=s=0")
    return ",".join(vf_parts)


async def render_studio_project(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Biên dịch Project Graph JSON thành lệnh FFmpeg render video đầu ra."""
    project = (
        await session.execute(select(EditorProject).where(EditorProject.id == project_id))
    ).scalar_one_or_none()
    if project is None or project.rendered_media_id is None:
        return

    media_facade = MediaFacade(session)
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin is None:
        project.render_status = "FAILED"
        await media_facade.fail_render_target_asset(
            media_id=project.rendered_media_id,
            reason="ffmpeg_not_installed",
        )
        await session.commit()
        return

    graph: dict[str, Any] = project.timeline_json
    video_clips: list[dict[str, Any]] = graph.get("tracks_video", [])
    if not video_clips:
        project.render_status = "FAILED"
        await media_facade.fail_render_target_asset(
            media_id=project.rendered_media_id,
            reason="empty_video_timeline",
        )
        await session.commit()
        return

    width, height = ASPECT_DIMENSIONS.get(project.aspect_ratio, (1080, 1920))
    storage = StorageAdapter()

    with tempfile.TemporaryDirectory(prefix="vyro_render_") as tmp:
        work_dir = Path(tmp)
        segment_files: list[Path] = []
        total_dur_ms = 0

        for idx, clip in enumerate(video_clips):
            src_id = clip.get("source_media_id")
            if not src_id:
                continue
            src_uid = uuid.UUID(str(src_id))
            local_src = storage.local_path(
                storage.public_bucket, f"media/{project.user_id}/{src_uid}/video.mp4"
            )
            if not local_src.exists():
                continue

            trim_in_s = float(clip.get("trim_in_ms", 0)) / 1000.0
            dur_ms = int(clip.get("end_ms", 3000)) - int(clip.get("start_ms", 0))
            total_dur_ms += dur_ms
            speed = float(clip.get("speed", 1.0))
            preset = str(clip.get("filter_preset") or graph.get("filter_preset") or "none")
            vf = build_ffmpeg_filter_for_clip(
                width=width, height=height, speed=speed, filter_preset=preset
            )
            seg_out = work_dir / f"seg_{idx}.mp4"
            res = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-protocol_whitelist",
                    "file",
                    "-ss",
                    f"{trim_in_s:.3f}",
                    "-t",
                    f"{(dur_ms / 1000.0):.3f}",
                    "-i",
                    str(local_src),
                    "-vf",
                    vf,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-c:a",
                    "aac",
                    str(seg_out),
                ],
                capture_output=True,
                timeout=120,
                check=False,
            )
            if res.returncode == 0 and seg_out.exists():
                segment_files.append(seg_out)

        if not segment_files:
            project.render_status = "FAILED"
            await media_facade.fail_render_target_asset(
                media_id=project.rendered_media_id,
                reason="no_renderable_segments",
            )
            await session.commit()
            return

        concat_list = work_dir / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in segment_files),
            encoding="utf-8",
        )
        final_mp4 = work_dir / "final.mp4"
        concat_res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_list),
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(final_mp4),
            ],
            capture_output=True,
            timeout=120,
            check=False,
        )
        if concat_res.returncode != 0 or not final_mp4.exists():
            project.render_status = "FAILED"
            await media_facade.fail_render_target_asset(
                media_id=project.rendered_media_id,
                reason="ffmpeg_concat_failed",
            )
            await session.commit()
            return

        out_key = f"media/{project.user_id}/{project.rendered_media_id}/video.mp4"
        storage.upload_file(
            local_file=final_mp4,
            bucket=storage.public_bucket,
            object_key=out_key,
            content_type="video/mp4",
        )
        pub_url = storage.build_public_cdn_url(out_key)
        await media_facade.complete_render_target_asset(
            media_id=project.rendered_media_id,
            public_url=pub_url,
            mp4_fallback_url=pub_url,
            hls_manifest_url=None,
            thumbnail_url=None,
            duration_ms=total_dur_ms,
            width=width,
            height=height,
            size_bytes=final_mp4.stat().st_size,
        )
        project.render_status = "COMPLETED"
        await session.commit()
