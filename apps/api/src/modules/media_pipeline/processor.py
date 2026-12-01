import json
import logging
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.event_bus import DomainEvent, event_bus
from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset
from modules.system_configs.service import SystemConfigService

logger = logging.getLogger(__name__)

# Chống Decompression Bomb / Pixel Flood
Image.MAX_IMAGE_PIXELS = 40_000_000


def detect_magic_mime(header: bytes) -> str | None:
    """Nhận diện MIME thực tế qua Magic Bytes (không tin phần mở rộng hay header client)."""
    if len(header) < 12:
        return None
    if header.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "image/webp"
    if header[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if header[4:8] == b"ftyp":
        brand = header[8:12]
        if brand == b"qt  ":
            return "video/quicktime"
        return "video/mp4"
    return None


def _probe_video(file_path: Path) -> dict[str, Any] | None:
    ffprobe_bin = shutil.which("ffprobe")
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


def _process_image_file(
    *,
    src_path: Path,
    work_dir: Path,
    media_kind: str,
) -> tuple[Path, Path, int, int]:
    """Giải mã ảnh, xóa 100% EXIF/GPS và tạo bản tối ưu WebP + Thumbnail."""
    with Image.open(src_path) as img:
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")

        if media_kind == "AVATAR":
            img = ImageOps.fit(img, (256, 256), method=Image.Resampling.LANCZOS)
        elif media_kind == "COVER":
            img = ImageOps.fit(img, (1500, 500), method=Image.Resampling.LANCZOS)
        else:
            img.thumbnail((2048, 2048), Image.Resampling.LANCZOS)

        width, height = img.size
        clean_path = work_dir / "image.webp"
        img.save(clean_path, format="WEBP", quality=90, method=4)

        thumb = img.copy()
        thumb.thumbnail((480, 480), Image.Resampling.LANCZOS)
        thumb_path = work_dir / "thumb.webp"
        thumb.save(thumb_path, format="WEBP", quality=82, method=4)
        return clean_path, thumb_path, width, height


def _transcode_video_ffmpeg(
    *,
    src_path: Path,
    work_dir: Path,
    source_height: int,
    max_height: int,
) -> tuple[Path | None, Path | None, Path | None, dict[str, Any]]:
    """Chạy FFmpeg tạo HLS adaptive bitrate + MP4 fallback + Thumbnail."""
    ffmpeg_bin = shutil.which("ffmpeg")
    if ffmpeg_bin is None:
        return None, None, None, {"transcoded": False, "reason": "ffmpeg_not_installed"}

    target_h = min(source_height or 1080, max_height)
    hls_dir = work_dir / "hls"
    hls_dir.mkdir(parents=True, exist_ok=True)
    master_m3u8 = hls_dir / "master.m3u8"
    mp4_out = work_dir / "fallback.mp4"
    thumb_out = work_dir / "thumb.jpg"

    # Tạo thumbnail tại giây thứ 1 (hoặc 0 nếu video cực ngắn)
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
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

    # Tạo bản MP4 H.264/AAC nén tối ưu + faststart
    mp4_res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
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
        timeout=150,
        check=False,
    )
    if mp4_res.returncode != 0:
        return None, None, None, {"transcoded": False, "reason": "ffmpeg_mp4_failed"}

    # Tạo HLS segments 2 giây
    hls_res = subprocess.run(
        [
            ffmpeg_bin,
            "-y",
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
        timeout=120,
        check=False,
    )
    variants: dict[str, Any] = {"transcoded": True, "height": target_h}
    return (
        hls_dir if hls_res.returncode == 0 and master_m3u8.exists() else None,
        mp4_out if mp4_out.exists() else None,
        thumb_out if thumb_out.exists() else None,
        variants,
    )


async def process_media_asset(session: AsyncSession, media_id: uuid.UUID) -> None:
    """Thực thi kiểm tra bảo mật & xử lý media từ Quarantine sang Public CDN."""
    row = (
        await session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
    ).scalar_one_or_none()
    if row is None or not row.quarantine_key:
        return

    storage = StorageAdapter()
    cfg_service = SystemConfigService(session)
    limits = await cfg_service.get_public_media_limits()

    row.status = "PROCESSING"
    await session.commit()

    async def fail_and_cleanup(reason: str) -> None:
        row.status = "FAILED"
        row.failure_reason = reason
        if row.quarantine_key:
            storage.delete_object(storage.quarantine_bucket, row.quarantine_key)
        await session.commit()
        await event_bus.publish(
            DomainEvent(
                event_name="media.failed",
                payload={"media_id": str(row.id), "owner_id": str(row.owner_id), "reason": reason},
            )
        )

    with tempfile.TemporaryDirectory(prefix="vyro_proc_") as tmp:
        work_dir = Path(tmp)
        raw_path = work_dir / "raw_input"
        try:
            storage.download_to_path(
                bucket=storage.quarantine_bucket,
                object_key=row.quarantine_key,
                dest=raw_path,
            )
        except Exception as exc:
            await fail_and_cleanup(f"Không thể đọc tệp từ vùng cách ly: {exc}")
            return

        with raw_path.open("rb") as f:
            header = f.read(4096)

        detected: str | None = None
        is_image_kind = row.media_kind in ("IMAGE", "AVATAR", "COVER")
        if row.media_kind == "DOCUMENT":
            # Tệp đính kèm Messenger: từ chối HTML/SVG/executable để chống Stored XSS
            if header.lstrip().startswith((b"<", b"MZ", b"\x7fELF")):
                await fail_and_cleanup("Tệp đính kèm không an toàn hoặc sai định dạng.")
                return
            base_key = f"media/{row.owner_id}/{row.id}"
            doc_key = f"{base_key}/{row.original_filename}"
            storage.upload_file(
                local_file=raw_path,
                bucket=storage.public_bucket,
                object_key=doc_key,
                content_type=row.declared_mime or "application/octet-stream",
            )
            row.detected_mime = row.declared_mime
            row.processed_size_bytes = raw_path.stat().st_size
            row.public_url = storage.build_public_cdn_url(doc_key)
            row.variants_json = {"kind": "document"}
        else:
            detected = detect_magic_mime(header)
            if detected is None:
                await fail_and_cleanup("Định dạng nhị phân tệp không hợp lệ hoặc bị giả mạo.")
                return
            row.detected_mime = detected

        if is_image_kind:
            if detected not in limits.allowed_image_mimes:
                await fail_and_cleanup("Tệp ảnh không thuộc định dạng JPG, PNG hoặc WEBP.")
                return
            try:
                clean_img, thumb_img, width, height = _process_image_file(
                    src_path=raw_path, work_dir=work_dir, media_kind=row.media_kind
                )
            except Exception:
                await fail_and_cleanup("Không thể giải mã ảnh hoặc ảnh vượt giới hạn pixel.")
                return

            base_key = f"media/{row.owner_id}/{row.id}"
            img_key = f"{base_key}/image.webp"
            thumb_key = f"{base_key}/thumb.webp"
            storage.upload_file(
                local_file=clean_img,
                bucket=storage.public_bucket,
                object_key=img_key,
                content_type="image/webp",
            )
            storage.upload_file(
                local_file=thumb_img,
                bucket=storage.public_bucket,
                object_key=thumb_key,
                content_type="image/webp",
            )
            row.width = width
            row.height = height
            row.processed_size_bytes = clean_img.stat().st_size + thumb_img.stat().st_size
            row.public_url = storage.build_public_cdn_url(img_key)
            row.thumbnail_url = storage.build_public_cdn_url(thumb_key)
            row.variants_json = {"format": "webp", "exif_stripped": True}

        elif row.media_kind == "VIDEO":
            if detected not in limits.allowed_video_mimes:
                await fail_and_cleanup("Tệp video không thuộc định dạng MP4, MOV hoặc WebM.")
                return

            probe = _probe_video(raw_path)
            source_height = 1080
            source_width = 1920
            duration_ms: int | None = None

            if probe is not None:
                fmt = probe.get("format", {})
                dur_sec = float(fmt.get("duration", 0) or 0)
                if dur_sec <= 0:
                    await fail_and_cleanup("Video không hợp lệ hoặc bị hỏng luồng dữ liệu.")
                    return
                if dur_sec > limits.video_max_duration_sec:
                    await fail_and_cleanup(
                        f"Thời lượng video ({int(dur_sec)}s) vượt giới hạn "
                        f"{limits.video_max_duration_sec}s."
                    )
                    return
                duration_ms = int(dur_sec * 1000)
                video_streams = [
                    s for s in probe.get("streams", []) if s.get("codec_type") == "video"
                ]
                if not video_streams:
                    await fail_and_cleanup("Tệp không chứa luồng video hợp lệ.")
                    return
                source_width = int(video_streams[0].get("width", 0) or 0)
                source_height = int(video_streams[0].get("height", 0) or 0)
                if source_height > limits.video_max_height * 2:
                    await fail_and_cleanup("Độ phân giải video đầu vào quá lớn.")
                    return

            hls_dir, mp4_out, thumb_out, variants = _transcode_video_ffmpeg(
                src_path=raw_path,
                work_dir=work_dir,
                source_height=source_height,
                max_height=limits.video_max_height,
            )

            base_key = f"media/{row.owner_id}/{row.id}"
            total_bytes = 0
            if hls_dir is not None:
                for seg_file in hls_dir.iterdir():
                    seg_key = f"{base_key}/hls/{seg_file.name}"
                    ctype = (
                        "application/vnd.apple.mpegurl"
                        if seg_file.suffix == ".m3u8"
                        else "video/mp2t"
                    )
                    storage.upload_file(
                        local_file=seg_file,
                        bucket=storage.public_bucket,
                        object_key=seg_key,
                        content_type=ctype,
                    )
                    total_bytes += seg_file.stat().st_size
                row.hls_manifest_url = storage.build_public_cdn_url(f"{base_key}/hls/master.m3u8")

            if mp4_out is not None:
                mp4_key = f"{base_key}/video.mp4"
                storage.upload_file(
                    local_file=mp4_out,
                    bucket=storage.public_bucket,
                    object_key=mp4_key,
                    content_type="video/mp4",
                )
                row.mp4_fallback_url = storage.build_public_cdn_url(mp4_key)
                row.public_url = row.mp4_fallback_url
                total_bytes += mp4_out.stat().st_size
            else:
                # Fallback khi máy dev chưa cài FFmpeg: đẩy nguyên tệp video đã kiểm magic bytes
                ext = "webm" if detected == "video/webm" else "mp4"
                raw_pub_key = f"{base_key}/video.{ext}"
                storage.upload_file(
                    local_file=raw_path,
                    bucket=storage.public_bucket,
                    object_key=raw_pub_key,
                    content_type=detected,
                )
                row.mp4_fallback_url = storage.build_public_cdn_url(raw_pub_key)
                row.public_url = row.mp4_fallback_url
                total_bytes += raw_path.stat().st_size

            if thumb_out is not None:
                thumb_key = f"{base_key}/thumb.jpg"
                storage.upload_file(
                    local_file=thumb_out,
                    bucket=storage.public_bucket,
                    object_key=thumb_key,
                    content_type="image/jpeg",
                )
                row.thumbnail_url = storage.build_public_cdn_url(thumb_key)
                total_bytes += thumb_out.stat().st_size

            row.duration_ms = duration_ms
            row.width = source_width
            row.height = min(source_height, limits.video_max_height)
            row.processed_size_bytes = total_bytes
            row.variants_json = variants

        # Xóa tệp thô trong Quarantine và đánh dấu READY
        storage.delete_object(storage.quarantine_bucket, row.quarantine_key)
        row.status = "READY"
        row.expires_at = None
        await session.commit()

        await event_bus.publish(
            DomainEvent(
                event_name="media.ready",
                payload={"media_id": str(row.id), "owner_id": str(row.owner_id)},
            )
        )
