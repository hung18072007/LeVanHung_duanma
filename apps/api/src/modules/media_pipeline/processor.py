import logging
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.event_bus import DomainEvent, event_bus
from core_shared.storage import StorageAdapter
from modules.media_pipeline.cdn import CDNDeliveryService
from modules.media_pipeline.image_service import process_image_variants
from modules.media_pipeline.models import MediaAsset, MediaProcessingJob, MediaVariant
from modules.media_pipeline.validation import (
    ALLOWED_AUDIO_MIMES,
    ALLOWED_DOCUMENT_MIMES,
    TERMINAL_REJECTED_STATES,
    compute_aspect_ratio,
    detect_magic_mime,
    is_safe_document_filename,
    scan_file_for_malware,
    validate_media_transition,
)
from modules.media_pipeline.video_service import (
    VideoProcessingTimeoutError,
    probe_video_metadata,
    transcode_video_ffmpeg,
)
from modules.system_configs.service import SystemConfigService

logger = logging.getLogger(__name__)

__all__ = ["detect_magic_mime", "process_media_asset"]


async def _upsert_variant(
    session: AsyncSession,
    *,
    media_id: uuid.UUID,
    variant_type: str,
    storage_key: str,
    mime_type: str,
    file_size: int,
    width: int | None = None,
    height: int | None = None,
    bitrate_kbps: int | None = None,
    codec: str | None = None,
) -> MediaVariant:
    existing = (
        await session.execute(
            select(MediaVariant).where(
                MediaVariant.media_id == media_id,
                MediaVariant.variant_type == variant_type,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        existing.storage_key = storage_key
        existing.mime_type = mime_type
        existing.file_size = file_size
        existing.width = width
        existing.height = height
        existing.bitrate_kbps = bitrate_kbps
        existing.codec = codec
        return existing

    variant = MediaVariant(
        media_id=media_id,
        variant_type=variant_type,
        storage_key=storage_key,
        mime_type=mime_type,
        file_size=file_size,
        width=width,
        height=height,
        bitrate_kbps=bitrate_kbps,
        codec=codec,
    )
    session.add(variant)
    return variant


async def process_media_asset(session: AsyncSession, media_id: uuid.UUID) -> None:
    """Thực thi kiểm tra bảo mật & xử lý media từ Quarantine sang Public/Private Storage."""
    t_start = time.monotonic()
    row = (
        await session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
    ).scalar_one_or_none()
    if row is None or not row.quarantine_key:
        return
    if row.status in TERMINAL_REJECTED_STATES:
        logger.warning(
            "Skipping terminal media asset",
            extra={"extra_fields": {"media_id": str(row.id), "status": row.status}},
        )
        return

    validate_media_transition(row.status, "PROCESSING")

    storage = StorageAdapter()
    cfg_service = SystemConfigService(session)
    limits = await cfg_service.get_public_media_limits()
    target_bucket = storage.bucket_for_visibility(row.visibility)
    is_public = row.visibility != "PRIVATE"
    cache_ctrl = (
        CDNDeliveryService.PUBLIC_IMMUTABLE_CACHE
        if is_public
        else CDNDeliveryService.PRIVATE_NO_STORE_CACHE
    )

    now = datetime.now(UTC)
    row.status = "PROCESSING"
    job = MediaProcessingJob(
        media_id=row.id,
        job_type=f"process_{row.media_kind.lower()}",
        status="PROCESSING",
        attempts=1,
        started_at=now,
    )
    session.add(job)
    await session.commit()

    async def fail_and_cleanup(reason: str, *, terminal_status: str = "FAILED") -> None:
        validate_media_transition(row.status, terminal_status)
        row.status = terminal_status
        row.failure_reason = reason
        job.status = "FAILED"
        job.error_message = reason
        job.completed_at = datetime.now(UTC)
        if row.quarantine_key:
            storage.delete_object(storage.quarantine_bucket, row.quarantine_key)
        await session.commit()
        logger.warning(
            "Media processing failed",
            extra={
                "extra_fields": {
                    "media_id": str(row.id),
                    "media_kind": row.media_kind,
                    "status": terminal_status,
                    "reason": reason,
                }
            },
        )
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

        scan_result = scan_file_for_malware(raw_path)
        row.scan_status = scan_result.status
        if scan_result.status == "INFECTED":
            await fail_and_cleanup(
                f"Phát hiện tệp chứa mã độc ({scan_result.detail or 'malware'}).",
                terminal_status="REJECTED",
            )
            return
        if scan_result.status == "ERROR":
            await fail_and_cleanup(scan_result.detail or "Lỗi quét bảo mật tệp.")
            return

        with raw_path.open("rb") as f:
            header = f.read(4096)

        detected: str | None = None
        is_image_kind = row.media_kind in ("IMAGE", "AVATAR", "COVER")
        if row.media_kind == "DOCUMENT":
            head_clean = header.lstrip()
            if (
                not is_safe_document_filename(row.original_filename)
                or row.declared_mime not in ALLOWED_DOCUMENT_MIMES
                or head_clean.startswith((b"<", b"MZ", b"\x7fELF", b"#!"))
            ):
                await fail_and_cleanup(
                    "Tệp đính kèm không an toàn hoặc sai định dạng.",
                    terminal_status="REJECTED",
                )
                return
            base_key = f"media/{row.owner_id}/{row.id}"
            doc_key = f"{base_key}/{row.original_filename}"
            storage.upload_file(
                local_file=raw_path,
                bucket=target_bucket,
                object_key=doc_key,
                content_type=row.declared_mime or "application/octet-stream",
                cache_control=cache_ctrl,
            )
            doc_size = raw_path.stat().st_size
            await _upsert_variant(
                session,
                media_id=row.id,
                variant_type="original",
                storage_key=doc_key,
                mime_type=row.declared_mime or "application/octet-stream",
                file_size=doc_size,
            )
            row.detected_mime = row.declared_mime
            row.processed_size_bytes = doc_size
            row.public_url = storage.build_public_cdn_url(doc_key) if is_public else None
            row.variants_json = {"kind": "document", "variants": ["original"]}
        elif row.media_kind == "AUDIO":
            detected = detect_magic_mime(header)
            # Container WebM/MP4 dùng chung magic header cho audio và video
            normalized_audio = (
                "audio/webm"
                if detected == "video/webm"
                else "audio/mp4"
                if detected == "video/mp4"
                else detected
            )
            if normalized_audio not in ALLOWED_AUDIO_MIMES:
                await fail_and_cleanup(
                    "Tệp âm thanh không hợp lệ hoặc bị giả mạo định dạng.",
                    terminal_status="REJECTED",
                )
                return
            audio_mime = (
                row.declared_mime if row.declared_mime in ALLOWED_AUDIO_MIMES else normalized_audio
            )
            row.detected_mime = normalized_audio
            probe = probe_video_metadata(raw_path)
            if isinstance(probe, dict):
                dur_sec = float((probe.get("format") or {}).get("duration", 0) or 0)
                if dur_sec > 0:
                    row.duration_ms = int(dur_sec * 1000)
            base_key = f"media/{row.owner_id}/{row.id}"
            audio_key = f"{base_key}/{row.original_filename}"
            storage.upload_file(
                local_file=raw_path,
                bucket=target_bucket,
                object_key=audio_key,
                content_type=audio_mime,
                cache_control=cache_ctrl,
            )
            audio_size = raw_path.stat().st_size
            await _upsert_variant(
                session,
                media_id=row.id,
                variant_type="original",
                storage_key=audio_key,
                mime_type=audio_mime,
                file_size=audio_size,
            )
            row.processed_size_bytes = audio_size
            row.public_url = storage.build_public_cdn_url(audio_key) if is_public else None
            row.variants_json = {"kind": "audio", "variants": ["original"]}
        else:
            detected = detect_magic_mime(header)
            if detected is None:
                await fail_and_cleanup(
                    "Định dạng nhị phân tệp không hợp lệ hoặc bị giả mạo.",
                    terminal_status="REJECTED",
                )
                return
            row.detected_mime = detected

        if is_image_kind:
            if detected not in limits.allowed_image_mimes:
                await fail_and_cleanup(
                    "Tệp ảnh không thuộc định dạng JPG, PNG hoặc WEBP.",
                    terminal_status="REJECTED",
                )
                return
            try:
                generated, width, height = process_image_variants(
                    src_path=raw_path, work_dir=work_dir, media_kind=row.media_kind
                )
            except Exception:
                await fail_and_cleanup(
                    "Không thể giải mã ảnh hoặc ảnh vượt giới hạn pixel.",
                    terminal_status="REJECTED",
                )
                return

            base_key = f"media/{row.owner_id}/{row.id}"
            total_size = 0
            variant_keys: dict[str, str] = {}
            for item in generated:
                obj_key = f"{base_key}/{item.file_path.name}"
                storage.upload_file(
                    local_file=item.file_path,
                    bucket=target_bucket,
                    object_key=obj_key,
                    content_type=item.mime_type,
                    cache_control=cache_ctrl,
                )
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type=item.variant_type,
                    storage_key=obj_key,
                    mime_type=item.mime_type,
                    file_size=item.file_size,
                    width=item.width,
                    height=item.height,
                )
                total_size += item.file_size
                variant_keys[item.variant_type] = obj_key

            row.width = width
            row.height = height
            row.aspect_ratio = compute_aspect_ratio(width, height)
            row.processed_size_bytes = total_size
            primary_key = variant_keys.get("large") or variant_keys.get("webp")
            thumb_key = variant_keys.get("thumbnail")
            if is_public:
                row.public_url = storage.build_public_cdn_url(primary_key) if primary_key else None
                row.thumbnail_url = storage.build_public_cdn_url(thumb_key) if thumb_key else None
            else:
                row.public_url = None
                row.thumbnail_url = None
            row.variants_json = {
                "format": "webp",
                "exif_stripped": True,
                "variants": sorted(variant_keys.keys()),
            }

        elif row.media_kind == "VIDEO":
            if detected not in limits.allowed_video_mimes:
                await fail_and_cleanup(
                    "Tệp video không thuộc định dạng MP4, MOV hoặc WebM.",
                    terminal_status="REJECTED",
                )
                return

            probe = probe_video_metadata(raw_path)
            source_height = 1080
            source_width = 1920
            duration_ms: int | None = None
            video_codec: str | None = None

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
                video_codec = str(video_streams[0].get("codec_name") or "") or None
                if source_height > limits.video_max_height * 2:
                    await fail_and_cleanup("Độ phân giải video đầu vào quá lớn.")
                    return

            try:
                tx = transcode_video_ffmpeg(
                    src_path=raw_path,
                    work_dir=work_dir,
                    source_height=source_height,
                    max_height=limits.video_max_height,
                )
            except VideoProcessingTimeoutError as exc:
                await fail_and_cleanup(str(exc))
                return

            base_key = f"media/{row.owner_id}/{row.id}"
            total_bytes = 0
            variants_meta: dict[str, Any] = dict(tx.variants_meta)
            out_h = min(source_height, limits.video_max_height)

            if tx.hls_dir is not None:
                hls_bytes = 0
                for seg_file in tx.hls_dir.iterdir():
                    seg_key = f"{base_key}/hls/{seg_file.name}"
                    ctype = (
                        "application/vnd.apple.mpegurl"
                        if seg_file.suffix == ".m3u8"
                        else "video/mp2t"
                    )
                    storage.upload_file(
                        local_file=seg_file,
                        bucket=target_bucket,
                        object_key=seg_key,
                        content_type=ctype,
                        cache_control=cache_ctrl,
                    )
                    hls_bytes += seg_file.stat().st_size
                total_bytes += hls_bytes
                hls_master_key = f"{base_key}/hls/master.m3u8"
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type="hls",
                    storage_key=hls_master_key,
                    mime_type="application/vnd.apple.mpegurl",
                    file_size=hls_bytes,
                    width=source_width,
                    height=out_h,
                    codec="h264",
                )
                row.hls_manifest_url = (
                    storage.build_public_cdn_url(hls_master_key) if is_public else None
                )

            if tx.mp4_out is not None:
                mp4_key = f"{base_key}/video.mp4"
                mp4_size = tx.mp4_out.stat().st_size
                storage.upload_file(
                    local_file=tx.mp4_out,
                    bucket=target_bucket,
                    object_key=mp4_key,
                    content_type="video/mp4",
                    cache_control=cache_ctrl,
                )
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type="original",
                    storage_key=mp4_key,
                    mime_type="video/mp4",
                    file_size=mp4_size,
                    width=source_width,
                    height=out_h,
                    codec="h264",
                )
                row.mp4_fallback_url = storage.build_public_cdn_url(mp4_key) if is_public else None
                row.public_url = row.mp4_fallback_url
                total_bytes += mp4_size
            else:
                ext = "webm" if detected == "video/webm" else "mp4"
                raw_pub_key = f"{base_key}/video.{ext}"
                raw_size = raw_path.stat().st_size
                storage.upload_file(
                    local_file=raw_path,
                    bucket=target_bucket,
                    object_key=raw_pub_key,
                    content_type=detected,
                    cache_control=cache_ctrl,
                )
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type="original",
                    storage_key=raw_pub_key,
                    mime_type=detected,
                    file_size=raw_size,
                    width=source_width,
                    height=out_h,
                    codec=video_codec,
                )
                row.mp4_fallback_url = (
                    storage.build_public_cdn_url(raw_pub_key) if is_public else None
                )
                row.public_url = row.mp4_fallback_url
                total_bytes += raw_size

            for q_label, q_path in tx.mp4_variants.items():
                q_key = f"{base_key}/video_{q_label}.mp4"
                q_size = q_path.stat().st_size
                storage.upload_file(
                    local_file=q_path,
                    bucket=target_bucket,
                    object_key=q_key,
                    content_type="video/mp4",
                    cache_control=cache_ctrl,
                )
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type=q_label,
                    storage_key=q_key,
                    mime_type="video/mp4",
                    file_size=q_size,
                    height=360 if q_label == "360p" else out_h,
                    codec="h264",
                )
                total_bytes += q_size

            if tx.thumb_out is not None:
                thumb_key = f"{base_key}/thumb.jpg"
                thumb_size = tx.thumb_out.stat().st_size
                storage.upload_file(
                    local_file=tx.thumb_out,
                    bucket=target_bucket,
                    object_key=thumb_key,
                    content_type="image/jpeg",
                    cache_control=cache_ctrl,
                )
                await _upsert_variant(
                    session,
                    media_id=row.id,
                    variant_type="poster",
                    storage_key=thumb_key,
                    mime_type="image/jpeg",
                    file_size=thumb_size,
                )
                row.thumbnail_url = storage.build_public_cdn_url(thumb_key) if is_public else None
                total_bytes += thumb_size

            row.duration_ms = duration_ms
            row.width = source_width
            row.height = out_h
            row.aspect_ratio = compute_aspect_ratio(source_width, out_h)
            row.processed_size_bytes = total_bytes
            row.variants_json = variants_meta

        # Xóa tệp thô trong Quarantine và đánh dấu READY
        storage.delete_object(storage.quarantine_bucket, row.quarantine_key)
        validate_media_transition(row.status, "READY")
        done_at = datetime.now(UTC)
        row.status = "READY"
        row.expires_at = None
        row.completed_at = done_at
        job.status = "COMPLETED"
        job.completed_at = done_at
        await session.commit()

        elapsed_ms = int((time.monotonic() - t_start) * 1000)
        logger.info(
            "Media processing completed",
            extra={
                "extra_fields": {
                    "media_id": str(row.id),
                    "media_kind": row.media_kind,
                    "visibility": row.visibility,
                    "scan_status": row.scan_status,
                    "elapsed_ms": elapsed_ms,
                }
            },
        )
        await event_bus.publish(
            DomainEvent(
                event_name="media.ready",
                payload={"media_id": str(row.id), "owner_id": str(row.owner_id)},
            )
        )
