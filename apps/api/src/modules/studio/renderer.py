import logging
import subprocess
import tempfile
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.storage import StorageAdapter
from modules.media_pipeline.facade import MediaFacade
from modules.media_pipeline.models import MediaAsset, MediaVariant
from modules.media_pipeline.video_service import resolve_ffmpeg_bin
from modules.studio.models import EditorProject, VideoExport

logger = logging.getLogger(__name__)

ASPECT_BASE_RATIOS: dict[str, tuple[int, int]] = {
    "9:16": (9, 16),
    "16:9": (16, 9),
    "1:1": (1, 1),
    "4:5": (4, 5),
    "3:4": (3, 4),
}


def resolve_export_dimensions(aspect_ratio: str, resolution: str) -> tuple[int, int]:
    """Tính toán chiều rộng/cao chẵn chuẩn encoder theo tỷ lệ và độ phân giải 720p/1080p."""
    short_side = 720 if resolution == "720p" else 1080
    rw, rh = ASPECT_BASE_RATIOS.get(aspect_ratio, (9, 16))
    if rw <= rh:
        w = short_side
        h = round(short_side * (rh / rw))
    else:
        h = short_side
        w = round(short_side * (rw / rh))
    w = w if w % 2 == 0 else w - 1
    h = h if h % 2 == 0 else h - 1
    return w, h


def build_atempo_chain(speed: float) -> str:
    """Xây dựng chuỗi filter atempo của FFmpeg (mỗi node nằm trong [0.5, 2.0])."""
    clamped = max(0.25, min(4.0, speed))
    parts: list[str] = []
    remaining = clamped
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5:
        parts.append("atempo=0.5")
        remaining /= 0.5
    parts.append(f"atempo={remaining:.4f}")
    return ",".join(parts)


def build_ffmpeg_filter_for_clip(
    *,
    width: int,
    height: int,
    speed: float,
    filter_preset: str,
    fit_mode: str = "fit",
    flip_h: bool = False,
    flip_v: bool = False,
    color_adjustments: dict[str, Any] | None = None,
    transition_in: str = "none",
    transition_duration_ms: int = 400,
) -> str:
    """Biên dịch bộ lọc scale/crop, lật hình, chỉnh màu, preset, fade và tốc độ cho từng clip."""
    vf_parts: list[str] = []
    if fit_mode == "fill":
        vf_parts.append(
            f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
        )
    else:
        vf_parts.append(
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black"
        )
    if flip_h:
        vf_parts.append("hflip")
    if flip_v:
        vf_parts.append("vflip")

    if abs(speed - 1.0) > 0.01:
        vf_parts.append(f"setpts=PTS/{speed:.4f}")

    adj = color_adjustments or {}
    brightness = max(-0.4, min(0.4, float(adj.get("brightness", 0.0)) / 100.0))
    contrast = max(0.5, min(1.8, 1.0 + float(adj.get("contrast", 0.0)) / 100.0))
    saturation = max(0.0, min(2.0, 1.0 + float(adj.get("saturation", 0.0)) / 100.0))
    if abs(brightness) > 0.005 or abs(contrast - 1.0) > 0.005 or abs(saturation - 1.0) > 0.005:
        vf_parts.append(
            f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}"
        )

    preset_map = {
        "obsidian": "eq=contrast=1.12:saturation=0.88:brightness=-0.03",
        "warm": "eq=contrast=1.04:saturation=1.20:brightness=0.03",
        "warm_film": "eq=contrast=1.06:saturation=1.18:brightness=0.02",
        "cool": "eq=contrast=1.08:saturation=0.94",
        "vintage": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
        "cinema": "eq=contrast=1.20:saturation=0.90:brightness=-0.03",
        "retro": "eq=contrast=1.12:saturation=1.24",
        "soft": "eq=contrast=0.90:brightness=0.05",
        "bright": "eq=brightness=0.10:saturation=1.10",
        "contrast": "eq=contrast=1.25:saturation=1.10",
        "cyber": "eq=contrast=1.18:saturation=1.28",
        "bw": "hue=s=0,eq=contrast=1.15",
        "dreamy": "eq=brightness=0.06:saturation=1.08",
    }
    if filter_preset in preset_map:
        vf_parts.append(preset_map[filter_preset])

    if transition_in in ("fade", "dissolve"):
        fade_sec = max(0.1, min(2.0, transition_duration_ms / 1000.0))
        vf_parts.append(f"fade=t=in:st=0:d={fade_sec:.2f}")

    return ",".join(vf_parts)


async def _resolve_media_to_local_file(
    *,
    session: AsyncSession,
    storage: StorageAdapter,
    owner_id: uuid.UUID,
    media_id: uuid.UUID,
    dest_dir: Path,
) -> Path | None:
    asset = (
        await session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
    ).scalar_one_or_none()
    if asset is None or asset.owner_id != owner_id or asset.status == "DELETED":
        return None

    bucket = storage.bucket_for_visibility(asset.visibility)
    # Ưu tiên bản variant đã xử lý (mp4_fallback, large, webp, original)
    variants = (
        (await session.execute(select(MediaVariant).where(MediaVariant.media_id == media_id)))
        .scalars()
        .all()
    )
    preferred_order = ("mp4_fallback", "original", "large", "webp", "medium")
    chosen_key: str | None = None
    for ptype in preferred_order:
        match = next((v for v in variants if v.variant_type == ptype), None)
        if match and storage.object_exists(bucket, match.storage_key):
            chosen_key = match.storage_key
            break

    if (
        chosen_key is None
        and asset.quarantine_key
        and storage.object_exists(storage.quarantine_bucket, asset.quarantine_key)
    ):
        ext = Path(asset.original_filename or "src.bin").suffix or ".bin"
        dest = dest_dir / f"{media_id}{ext}"
        return storage.download_to_path(
            bucket=storage.quarantine_bucket,
            object_key=asset.quarantine_key,
            dest=dest,
        )

    if chosen_key is None:
        return None

    ext = Path(chosen_key).suffix or ".mp4"
    dest = dest_dir / f"{media_id}{ext}"
    return storage.download_to_path(bucket=bucket, object_key=chosen_key, dest=dest)


async def _fail_export(
    session: AsyncSession,
    export: VideoExport,
    project: EditorProject | None,
    media_facade: MediaFacade,
    reason: str,
) -> None:
    export.status = "FAILED"
    export.progress = 0
    export.error_message = reason
    export.completed_at = datetime.now(UTC)
    if project is not None:
        project.render_status = "FAILED"
    if export.output_media_id is not None:
        await media_facade.fail_render_target_asset(
            media_id=export.output_media_id,
            reason=reason,
        )
    await session.commit()


async def run_video_export(session: AsyncSession, export_id: uuid.UUID) -> None:
    """Thực thi export video trên worker ARQ / background bằng FFmpeg thực tế."""
    export = (
        await session.execute(select(VideoExport).where(VideoExport.id == export_id))
    ).scalar_one_or_none()
    if export is None or export.status == "CANCELED":
        return

    project = (
        await session.execute(select(EditorProject).where(EditorProject.id == export.project_id))
    ).scalar_one_or_none()
    media_facade = MediaFacade(session)
    if project is None:
        await _fail_export(session, export, None, media_facade, "project_not_found")
        return

    export.status = "VALIDATING"
    export.progress = 5
    export.started_at = datetime.now(UTC)
    await session.commit()

    ffmpeg_bin = resolve_ffmpeg_bin()
    if ffmpeg_bin is None:
        await _fail_export(
            session,
            export,
            project,
            media_facade,
            "ffmpeg_not_installed: Máy chủ chưa có FFmpeg. "
            "Hãy chạy Docker Compose hoặc cài ffmpeg trên PATH để kết xuất MP4.",
        )
        return

    graph: dict[str, Any] = project.timeline_json
    video_clips: list[dict[str, Any]] = graph.get("tracks_video", [])
    if not video_clips:
        await _fail_export(
            session, export, project, media_facade, "empty_video_timeline: Timeline chưa có clip."
        )
        return

    width, height = resolve_export_dimensions(export.aspect_ratio, export.resolution)
    storage = StorageAdapter()
    settings = get_settings()
    threads = max(1, settings.ffmpeg_threads)
    timeout_sec = max(30, settings.ffmpeg_timeout_seconds)

    with tempfile.TemporaryDirectory(prefix="vyro_export_") as tmp:
        work_dir = Path(tmp)
        segment_files: list[Path] = []
        total_dur_ms = 0

        export.status = "PROCESSING"
        export.progress = 15
        await session.commit()

        for idx, clip in enumerate(video_clips):
            await session.refresh(export)
            if export.status == "CANCELED":
                return

            src_id = clip.get("source_media_id")
            if not src_id:
                continue
            local_src = await _resolve_media_to_local_file(
                session=session,
                storage=storage,
                owner_id=export.user_id,
                media_id=uuid.UUID(str(src_id)),
                dest_dir=work_dir,
            )
            if local_src is None or not local_src.exists():
                continue

            start_ms = int(clip.get("start_ms", 0))
            end_ms = int(clip.get("end_ms", start_ms + 3000))
            dur_ms = max(200, end_ms - start_ms)
            total_dur_ms += dur_ms
            trim_in_s = float(clip.get("trim_in_ms", 0)) / 1000.0
            speed = float(clip.get("speed", 1.0))
            preset = str(clip.get("filter_preset") or graph.get("filter_preset") or "original")
            clip_kind = str(clip.get("kind") or "VIDEO").upper()

            vf = build_ffmpeg_filter_for_clip(
                width=width,
                height=height,
                speed=speed,
                filter_preset=preset,
                fit_mode=str(clip.get("fit_mode") or "fit"),
                flip_h=bool(clip.get("flip_h", False)),
                flip_v=bool(clip.get("flip_v", False)),
                color_adjustments=clip.get("color_adjustments") or {},
                transition_in=str(clip.get("transition") or "none"),
                transition_duration_ms=int(clip.get("transition_duration_ms", 400)),
            )

            seg_out = work_dir / f"seg_{idx}.mp4"
            cmd: list[str] = [
                ffmpeg_bin,
                "-y",
                "-threads",
                str(threads),
                "-protocol_whitelist",
                "file",
            ]
            if clip_kind == "IMAGE":
                cmd.extend(["-loop", "1", "-t", f"{dur_ms / 1000.0:.3f}", "-i", str(local_src)])
                cmd.extend(
                    [
                        "-f",
                        "lavfi",
                        "-t",
                        f"{dur_ms / 1000.0:.3f}",
                        "-i",
                        "anullsrc=r=44100:cl=stereo",
                    ]
                )
            else:
                src_span_s = (dur_ms / 1000.0) * speed
                cmd.extend(
                    ["-ss", f"{trim_in_s:.3f}", "-t", f"{src_span_s:.3f}", "-i", str(local_src)]
                )

            cmd.extend(["-vf", vf, "-r", str(export.fps)])
            crf = "20" if export.quality == "high" else "25"
            cmd.extend(
                ["-c:v", "libx264", "-preset", "veryfast", "-crf", crf, "-pix_fmt", "yuv420p"]
            )

            if clip_kind != "IMAGE":
                mute_orig = bool(clip.get("mute_original", False))
                vol = 0.0 if mute_orig else float(clip.get("volume", 1.0))
                af = f"{build_atempo_chain(speed)},volume={vol:.2f}"
                cmd.extend(["-af", af])
            cmd.extend(["-c:a", "aac", "-shortest", str(seg_out)])

            res = subprocess.run(cmd, capture_output=True, timeout=timeout_sec, check=False)
            if res.returncode == 0 and seg_out.exists():
                segment_files.append(seg_out)

            export.progress = min(75, 15 + int(((idx + 1) / max(1, len(video_clips))) * 55))
            await session.commit()

        if not segment_files:
            await _fail_export(
                session,
                export,
                project,
                media_facade,
                "no_renderable_segments: Không tìm thấy nguồn media hợp lệ trên storage để render.",
            )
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
                "-threads",
                str(threads),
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
            timeout=timeout_sec,
            check=False,
        )
        if concat_res.returncode != 0 or not final_mp4.exists():
            await _fail_export(session, export, project, media_facade, "ffmpeg_concat_failed")
            return

        # Mix audio track đầu tiên nếu có (tùy chọn bổ sung nhạc nền)
        audio_tracks: list[dict[str, Any]] = graph.get("tracks_audio", [])
        if audio_tracks and audio_tracks[0].get("source_media_id"):
            aud_id = uuid.UUID(str(audio_tracks[0]["source_media_id"]))
            aud_file = await _resolve_media_to_local_file(
                session=session,
                storage=storage,
                owner_id=export.user_id,
                media_id=aud_id,
                dest_dir=work_dir,
            )
            if aud_file and aud_file.exists():
                mixed_mp4 = work_dir / "final_audio.mp4"
                bgm_vol = (
                    0.0
                    if audio_tracks[0].get("muted")
                    else float(audio_tracks[0].get("volume", 0.7))
                )
                mix_res = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-i",
                        str(final_mp4),
                        "-i",
                        str(aud_file),
                        "-filter_complex",
                        f"[0:a]volume=1.0[a0];[1:a]volume={bgm_vol:.2f}[a1];[a0][a1]amix=inputs=2:duration=first:dropout_transition=2[aout]",
                        "-map",
                        "0:v",
                        "-map",
                        "[aout]",
                        "-c:v",
                        "copy",
                        "-c:a",
                        "aac",
                        "-movflags",
                        "+faststart",
                        str(mixed_mp4),
                    ],
                    capture_output=True,
                    timeout=timeout_sec,
                    check=False,
                )
                if mix_res.returncode == 0 and mixed_mp4.exists():
                    final_mp4 = mixed_mp4

        await session.refresh(export)
        if export.status == "CANCELED":
            return

        export.status = "UPLOADING"
        export.progress = 85
        await session.commit()

        target_media_id = export.output_media_id
        if target_media_id is None:
            target_media_id = await media_facade.create_render_target_asset(
                owner_id=export.user_id, title=project.title
            )
            export.output_media_id = target_media_id

        out_key = f"media/{export.user_id}/{target_media_id}/video.mp4"
        storage.upload_file(
            local_file=final_mp4,
            bucket=storage.public_bucket,
            object_key=out_key,
            content_type="video/mp4",
        )
        pub_url = storage.build_public_cdn_url(out_key)

        thumb_path = work_dir / "thumb.jpg"
        thumb_url: str | None = None
        thumb_res = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-ss",
                "00:00:00.5",
                "-i",
                str(final_mp4),
                "-vframes",
                "1",
                str(thumb_path),
            ],
            capture_output=True,
            timeout=20,
            check=False,
        )
        if thumb_res.returncode == 0 and thumb_path.exists():
            thumb_key = f"media/{export.user_id}/{target_media_id}/thumb.jpg"
            storage.upload_file(
                local_file=thumb_path,
                bucket=storage.public_bucket,
                object_key=thumb_key,
                content_type="image/jpeg",
            )
            thumb_url = storage.build_public_cdn_url(thumb_key)

        await media_facade.complete_render_target_asset(
            media_id=target_media_id,
            public_url=pub_url,
            mp4_fallback_url=pub_url,
            hls_manifest_url=None,
            thumbnail_url=thumb_url,
            duration_ms=total_dur_ms,
            width=width,
            height=height,
            size_bytes=final_mp4.stat().st_size,
        )
        project.render_status = "COMPLETED"
        project.rendered_media_id = target_media_id
        export.status = "COMPLETED"
        export.progress = 100
        export.completed_at = datetime.now(UTC)
        await session.commit()


async def render_studio_project(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Tương thích với endpoint cũ POST /studio/projects/{id}/render (Phase 2)."""
    project = (
        await session.execute(select(EditorProject).where(EditorProject.id == project_id))
    ).scalar_one_or_none()
    if project is None or project.rendered_media_id is None:
        return

    media_facade = MediaFacade(session)
    ffmpeg_bin = resolve_ffmpeg_bin()
    if ffmpeg_bin is None:
        project.render_status = "FAILED"
        await media_facade.fail_render_target_asset(
            media_id=project.rendered_media_id,
            reason="ffmpeg_not_installed",
        )
        await session.commit()
        return

    temp_export = VideoExport(
        id=uuid.uuid4(),
        project_id=project.id,
        user_id=project.user_id,
        status="QUEUED",
        progress=0,
        output_media_id=project.rendered_media_id,
        output_format="mp4",
        resolution="1080p",
        fps=project.fps or 30,
        quality="high",
        aspect_ratio=project.aspect_ratio,
        filename=f"{project.title[:40]}.mp4",
    )
    session.add(temp_export)
    await session.commit()
    await run_video_export(session, temp_export.id)
