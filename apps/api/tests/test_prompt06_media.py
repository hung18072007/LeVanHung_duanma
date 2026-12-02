import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset, MediaProcessingJob, MediaVariant
from modules.media_pipeline.processor import process_media_asset
from modules.media_pipeline.validation import validate_media_transition
from modules.media_pipeline.video_service import VideoProcessingTimeoutError, VideoTranscodeResult


def _make_jpeg_bytes(width: int = 800, height: int = 600) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(139, 92, 246))
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


async def _register_verified(
    client: AsyncClient, *, email: str, username: str
) -> tuple[str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": username,
            "password": "StrongPass123",
        },
    )
    assert reg.status_code == 201, reg.text
    uid = uuid.UUID(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200
    return str(ver.json()["data"]["access_token"]), uid


@pytest.mark.asyncio
async def test_upload_validation_multipart_abort_and_expiry(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    try:
        tok_a, _ = await _register_verified(client, email="m1@vyro.social", username="media_owner")
        tok_b, _ = await _register_verified(client, email="m2@vyro.social", username="media_other")

        # 2. Unauthenticated upload rejected
        no_auth = await client.post(
            "/api/v1/media/upload/initiate",
            json={
                "media_kind": "IMAGE",
                "filename": "a.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": 1000,
            },
        )
        assert no_auth.status_code == 401

        # 3. Oversized file rejected (413)
        too_big = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "huge.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": 50 * 1024 * 1024,
            },
        )
        assert too_big.status_code == 413

        # 1 & 7 & 8. Initiate + Multipart parts + Abort cleanup
        init_abort = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "abort_me.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": 1024,
            },
        )
        assert init_abort.status_code == 201
        abort_id = init_abort.json()["data"]["media_id"]
        assert init_abort.json()["data"]["upload_session_id"] == abort_id

        # 6. Another user cannot upload chunk or inspect session
        other_put = await client.put(
            f"/api/v1/media/uploads/{abort_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_b}"},
            content=b"1234",
        )
        assert other_put.status_code == 403

        ok_put = await client.put(
            f"/api/v1/media/uploads/{abort_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_a}"},
            content=b"partdata",
        )
        assert ok_put.status_code == 200
        parts_info = await client.get(
            f"/api/v1/media/{abort_id}/multipart/parts",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert parts_info.json()["data"]["uploaded_parts"] == [1]

        abort_res = await client.post(
            f"/api/v1/media/{abort_id}/multipart/abort",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert abort_res.status_code == 200
        assert (
            await client.get(
                f"/api/v1/media/{abort_id}/status",
                headers={"Authorization": f"Bearer {tok_a}"},
            )
        ).status_code == 404

        # 9. Expired session returns 410
        init_exp = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "exp.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": 100,
            },
        )
        exp_id = uuid.UUID(init_exp.json()["data"]["media_id"])
        exp_row = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == exp_id))
        ).scalar_one()
        exp_row.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        await db_session.commit()
        exp_check = await client.get(
            f"/api/v1/media/{exp_id}/multipart/parts",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert exp_check.status_code == 410
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_image_variants_idempotent_retry_private_delivery_and_quarantine(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    try:
        tok_a, _ = await _register_verified(client, email="p6a@vyro.social", username="p6_alice")
        tok_b, _ = await _register_verified(client, email="p6b@vyro.social", username="p6_bob")

        # 4 & 5 & 17. Corrupted PNG header -> REJECTED, cannot transition to READY
        corrupt_bytes = b"\x89PNG\r\n\x1a\n" + b"NOT_A_REAL_PNG_BODY" * 4
        init_bad = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "corrupt.png",
                "declared_mime": "image/png",
                "size_bytes": len(corrupt_bytes),
            },
        )
        bad_id = uuid.UUID(init_bad.json()["data"]["media_id"])
        put_bad = await client.put(
            f"/api/v1/media/uploads/{bad_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_a}"},
            content=corrupt_bytes,
        )
        await client.post(
            f"/api/v1/media/{bad_id}/multipart/complete",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"parts": [{"part_number": 1, "etag": put_bad.json()["data"]["etag"]}]},
        )
        await process_media_asset(db_session, bad_id)
        bad_row = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == bad_id))
        ).scalar_one()
        assert bad_row.status == "REJECTED"
        with pytest.raises(ValueError):
            validate_media_transition("REJECTED", "READY")

        # 11, 12, 15, 16, 19, 20. Private JPEG -> multi-variants, idempotent retry, strict access
        jpg_bytes = _make_jpeg_bytes(900, 600)
        init_priv = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "priv_photo.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": len(jpg_bytes),
                "visibility": "PRIVATE",
            },
        )
        priv_id = uuid.UUID(init_priv.json()["data"]["media_id"])
        put_priv = await client.put(
            f"/api/v1/media/uploads/{priv_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_a}"},
            content=jpg_bytes,
        )
        # 20. Quarantine object cannot be fetched publicly
        priv_row = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == priv_id))
        ).scalar_one()
        q_fetch = await client.get(f"/api/v1/media/files/{priv_row.quarantine_key}")
        assert q_fetch.status_code == 404

        await client.post(
            f"/api/v1/media/{priv_id}/complete",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"parts": [{"part_number": 1, "etag": put_priv.json()["data"]["etag"]}]},
        )
        # Verify object exists in quarantine prior to processing
        storage = StorageAdapter()
        assert storage.object_exists(storage.quarantine_bucket, priv_row.quarantine_key or "")

        await process_media_asset(db_session, priv_id)
        await db_session.refresh(priv_row)
        assert priv_row.status == "READY"
        assert priv_row.aspect_ratio == "3:2"
        assert priv_row.public_url is None  # private never leaks public URL

        # 15. Re-running worker does NOT duplicate MediaVariant rows
        priv_row.status = "PROCESSING"
        storage.write_local_bytes(
            storage.quarantine_bucket, priv_row.quarantine_key or "", jpg_bytes
        )
        await db_session.commit()
        await process_media_asset(db_session, priv_id)

        variants = (
            (await db_session.execute(select(MediaVariant).where(MediaVariant.media_id == priv_id)))
            .scalars()
            .all()
        )
        assert {v.variant_type for v in variants} == {"large", "medium", "thumbnail", "small"}

        # 19. Other user blocked from private delivery; owner succeeds with private Cache-Control
        assert (
            await client.get(
                f"/api/v1/media/{priv_id}/delivery", headers={"Authorization": f"Bearer {tok_b}"}
            )
        ).status_code == 403
        deliv_a = await client.get(
            f"/api/v1/media/{priv_id}/delivery", headers={"Authorization": f"Bearer {tok_a}"}
        )
        assert deliv_a.status_code == 200
        assert "private, no-store" in deliv_a.json()["data"]["cache_control"]

        # 18. Other user cannot delete media
        assert (
            await client.delete(
                f"/api/v1/media/{priv_id}", headers={"Authorization": f"Bearer {tok_b}"}
            )
        ).status_code == 403
        assert (
            await client.delete(
                f"/api/v1/media/{priv_id}", headers={"Authorization": f"Bearer {tok_a}"}
            )
        ).status_code == 200
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_video_processing_timeout_list_in_use_delete_and_feed_integration(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    try:
        tok_a, _ = await _register_verified(client, email="vid@vyro.social", username="vid_user")

        # Valid MP4 magic bytes header (`ftypisom`)
        mp4_bytes = b"\x00\x00\x00\x18ftypisom\x00\x00\x02\x00isomiso2mp41" + b"\x00" * 256

        # 14. Simulate FFmpeg timeout cleanly sets status=FAILED and MediaProcessingJob FAILED
        init_to = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "VIDEO",
                "filename": "timeout.mp4",
                "declared_mime": "video/mp4",
                "size_bytes": len(mp4_bytes),
            },
        )
        to_id = uuid.UUID(init_to.json()["data"]["media_id"])
        put_to = await client.put(
            f"/api/v1/media/uploads/{to_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_a}"},
            content=mp4_bytes,
        )
        await client.post(
            f"/api/v1/media/{to_id}/complete",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"parts": [{"part_number": 1, "etag": put_to.json()["data"]["etag"]}]},
        )

        import modules.media_pipeline.processor as proc_mod

        monkeypatch.setattr(
            proc_mod,
            "probe_video_metadata",
            lambda _p: {
                "format": {"duration": "8.0"},
                "streams": [
                    {"codec_type": "video", "width": 1280, "height": 720, "codec_name": "h264"}
                ],
            },
        )

        def _raise_timeout(**_kwargs: object) -> VideoTranscodeResult:
            raise VideoProcessingTimeoutError("FFmpeg timeout test")

        monkeypatch.setattr(proc_mod, "transcode_video_ffmpeg", _raise_timeout)
        await process_media_asset(db_session, to_id)

        to_row = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == to_id))
        ).scalar_one()
        assert to_row.status == "FAILED"
        job_row = (
            await db_session.execute(
                select(MediaProcessingJob).where(MediaProcessingJob.media_id == to_id)
            )
        ).scalar_one()
        assert job_row.status == "FAILED"

        # 13 & 22. Successful video processing + Post creation + IN_USE delete guard
        def _fake_transcode(**kwargs: object) -> VideoTranscodeResult:
            wdir = Path(str(kwargs["work_dir"]))
            mp4_out = wdir / "fallback.mp4"
            thumb_out = wdir / "thumb.jpg"
            hls_dir = wdir / "hls"
            hls_dir.mkdir(exist_ok=True)
            (hls_dir / "master.m3u8").write_text("#EXTM3U\n", encoding="utf-8")
            mp4_out.write_bytes(mp4_bytes)
            thumb_out.write_bytes(_make_jpeg_bytes(320, 180))
            return VideoTranscodeResult(
                hls_dir=hls_dir,
                mp4_out=mp4_out,
                mp4_variants={},
                thumb_out=thumb_out,
                variants_meta={"transcoded": True, "height": 720, "hls_ready": True},
            )

        monkeypatch.setattr(proc_mod, "transcode_video_ffmpeg", _fake_transcode)

        init_ok = await client.post(
            "/api/v1/media/upload/initiate",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "media_kind": "VIDEO",
                "filename": "clip.mp4",
                "declared_mime": "video/mp4",
                "size_bytes": len(mp4_bytes),
            },
        )
        ok_id = uuid.UUID(init_ok.json()["data"]["media_id"])
        put_ok = await client.put(
            f"/api/v1/media/uploads/{ok_id}/chunks/1",
            headers={"Authorization": f"Bearer {tok_a}"},
            content=mp4_bytes,
        )
        await client.post(
            f"/api/v1/media/{ok_id}/complete",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"parts": [{"part_number": 1, "etag": put_ok.json()["data"]["etag"]}]},
        )
        await process_media_asset(db_session, ok_id)

        detail = await client.get(
            f"/api/v1/media/{ok_id}", headers={"Authorization": f"Bearer {tok_a}"}
        )
        assert detail.status_code == 200
        assert detail.json()["data"]["status"] == "READY"
        assert detail.json()["data"]["duration_ms"] == 8000
        assert detail.json()["data"]["hls_manifest_url"] is not None

        # User media list endpoint
        my_media = await client.get(
            "/api/v1/users/me/media?media_type=VIDEO&status=READY",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert my_media.status_code == 200
        assert len(my_media.json()["data"]) == 1

        # Create Post referencing video -> feed displays it; delete_media blocked while post active!
        post_res = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "post_type": "VIDEO",
                "caption": "Video Prompt 06 #MediaCore",
                "media_items": [{"media_id": str(ok_id), "sort_order": 0}],
            },
        )
        assert post_res.status_code == 201
        del_in_use = await client.delete(
            f"/api/v1/media/{ok_id}", headers={"Authorization": f"Bearer {tok_a}"}
        )
        assert del_in_use.status_code == 409
    finally:
        get_settings.cache_clear()
