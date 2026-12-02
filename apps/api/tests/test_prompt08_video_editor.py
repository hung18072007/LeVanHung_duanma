import subprocess
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from core_shared.storage import StorageAdapter
from modules.media_pipeline.models import MediaAsset
from modules.studio import renderer as studio_renderer


async def _create_active_user(
    client: AsyncClient, *, email: str, username: str, display_name: str
) -> tuple[str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201, reg.text
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200, ver.text
    data = ver.json()["data"]
    return str(data["access_token"]), uuid.UUID(data["user"]["id"])


async def _seed_ready_video_media(
    db_session: AsyncSession, storage: StorageAdapter, owner_id: uuid.UUID
) -> uuid.UUID:
    media_id = uuid.uuid4()
    key = f"media/{owner_id}/{media_id}/video.mp4"
    storage.write_local_bytes(storage.public_bucket, key, b"\x00\x00\x00\x18ftypmp42")
    from modules.media_pipeline.models import MediaVariant

    asset = MediaAsset(
        id=media_id,
        owner_id=owner_id,
        media_kind="VIDEO",
        status="READY",
        visibility="PUBLIC",
        scan_status="CLEAN",
        original_filename="clip.mp4",
        declared_mime="video/mp4",
        detected_mime="video/mp4",
        size_bytes=128,
        duration_ms=5000,
        width=720,
        height=1280,
        public_url=storage.build_public_cdn_url(key),
        mp4_fallback_url=storage.build_public_cdn_url(key),
    )
    db_session.add(asset)
    db_session.add(
        MediaVariant(
            id=uuid.uuid4(),
            media_id=media_id,
            variant_type="mp4_fallback",
            storage_key=key,
            mime_type="video/mp4",
            file_size=128,
            width=720,
            height=1280,
        )
    )
    await db_session.commit()
    return media_id


async def test_video_project_crud_duplicate_timeline_assets_and_idor(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    try:
        storage = StorageAdapter()
        tok_a, uid_a = await _create_active_user(
            client, email="ve1@vyro.social", username="ve_user1", display_name="Editor A"
        )
        tok_b, _ = await _create_active_user(
            client, email="ve2@vyro.social", username="ve_user2", display_name="Editor B"
        )

        media_a = await _seed_ready_video_media(db_session, storage, uid_a)

        # Unauthorized without token
        unauth = await client.get("/api/v1/video-projects")
        assert unauth.status_code == 401

        # Create project
        c_res = await client.post(
            "/api/v1/video-projects",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "title": "Travel Reel",
                "aspect_ratio": "9:16",
                "canvas_width": 1080,
                "canvas_height": 1920,
                "fps": 30,
            },
        )
        assert c_res.status_code == 201, c_res.text
        proj_id = c_res.json()["data"]["id"]

        # Attach owned asset
        a_res = await client.post(
            f"/api/v1/video-projects/{proj_id}/assets",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"media_id": str(media_a), "asset_type": "VIDEO", "title": "clip.mp4"},
        )
        assert a_res.status_code == 201, a_res.text
        asset_id = a_res.json()["data"]["id"]

        # Update timeline with clip
        tl_res = await client.put(
            f"/api/v1/video-projects/{proj_id}/timeline",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "tracks_video": [
                    {
                        "clip_id": "clip-1",
                        "source_media_id": str(media_a),
                        "start_ms": 0,
                        "end_ms": 4000,
                        "trim_in_ms": 500,
                        "trim_out_ms": 4500,
                        "speed": 1.0,
                        "filter_preset": "warm",
                    }
                ],
                "overlays": [
                    {
                        "overlay_id": "txt-1",
                        "kind": "TEXT",
                        "content": "Xin chào VYRO",
                        "start_ms": 0,
                        "end_ms": 3000,
                    }
                ],
            },
        )
        assert tl_res.status_code == 200, tl_res.text
        assert tl_res.json()["data"]["duration_ms"] == 4000

        # Anti-IDOR checks for User B
        for method, path in [
            ("GET", f"/api/v1/video-projects/{proj_id}"),
            ("PATCH", f"/api/v1/video-projects/{proj_id}"),
            ("DELETE", f"/api/v1/video-projects/{proj_id}"),
            ("GET", f"/api/v1/video-projects/{proj_id}/timeline"),
            ("GET", f"/api/v1/video-projects/{proj_id}/assets"),
            ("POST", f"/api/v1/video-projects/{proj_id}/duplicate"),
        ]:
            resp = await client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {tok_b}"},
                json={"title": "Hacked"} if method == "PATCH" else None,
            )
            assert resp.status_code == 403, (
                f"Expected 403 on {method} {path}, got {resp.status_code}"
            )

        # Duplicate project copies assets & resets render_status
        dup_res = await client.post(
            f"/api/v1/video-projects/{proj_id}/duplicate",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert dup_res.status_code == 201, dup_res.text
        dup_id = dup_res.json()["data"]["id"]
        assert dup_id != proj_id
        dup_assets = await client.get(
            f"/api/v1/video-projects/{dup_id}/assets",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert len(dup_assets.json()["data"]) == 1

        # Remove asset & delete duplicated project
        del_asset = await client.delete(
            f"/api/v1/video-projects/{proj_id}/assets/{asset_id}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert del_asset.status_code == 200
        del_dup = await client.delete(
            f"/api/v1/video-projects/{dup_id}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert del_dup.status_code == 200
    finally:
        get_settings.cache_clear()


async def test_video_export_lifecycle_honest_no_ffmpeg_mock_ffmpeg_and_cancel(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    try:
        storage = StorageAdapter()
        tok, uid = await _create_active_user(
            client, email="exp1@vyro.social", username="exp_user1", display_name="Exporter"
        )
        tok_other, _ = await _create_active_user(
            client, email="exp2@vyro.social", username="exp_user2", display_name="Other"
        )
        media_id = await _seed_ready_video_media(db_session, storage, uid)

        c_res = await client.post(
            "/api/v1/video-projects",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "title": "Exportable Project",
                "aspect_ratio": "9:16",
                "timeline_json": {
                    "tracks_video": [
                        {
                            "clip_id": "c1",
                            "source_media_id": str(media_id),
                            "start_ms": 0,
                            "end_ms": 3000,
                            "speed": 1.0,
                            "filter_preset": "warm",
                        }
                    ]
                },
            },
        )
        proj_id = c_res.json()["data"]["id"]

        # 1. Create export -> QUEUED
        ex1 = await client.post(
            f"/api/v1/video-projects/{proj_id}/exports",
            headers={"Authorization": f"Bearer {tok}"},
            json={"resolution": "720p", "fps": 30, "quality": "high", "filename": "my clip.mp4"},
        )
        assert ex1.status_code == 202, ex1.text
        export_id_1 = uuid.UUID(ex1.json()["data"]["id"])
        assert ex1.json()["data"]["status"] == "QUEUED"
        assert ex1.json()["data"]["filename"] == "my_clip.mp4"

        # Ownership check on export status & cancel
        forb = await client.get(
            f"/api/v1/video-exports/{export_id_1}",
            headers={"Authorization": f"Bearer {tok_other}"},
        )
        assert forb.status_code == 403

        # Run worker when FFmpeg is NOT available -> must honestly mark FAILED
        monkeypatch.setattr(studio_renderer, "resolve_ffmpeg_bin", lambda: None)
        await studio_renderer.run_video_export(db_session, export_id_1)

        st1 = await client.get(
            f"/api/v1/video-exports/{export_id_1}",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert st1.json()["data"]["status"] == "FAILED"
        assert "ffmpeg_not_installed" in (st1.json()["data"]["error_message"] or "")

        # 2. Test Cancel flow
        ex2 = await client.post(
            f"/api/v1/video-projects/{proj_id}/exports",
            headers={"Authorization": f"Bearer {tok}"},
            json={"resolution": "1080p", "fps": 30, "quality": "standard"},
        )
        assert ex2.status_code == 202
        export_id_2 = ex2.json()["data"]["id"]
        can = await client.post(
            f"/api/v1/video-exports/{export_id_2}/cancel",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert can.status_code == 200
        assert can.json()["data"]["status"] == "CANCELED"

        # 3. Mock FFmpeg success -> completes MP4 & downloadable + READY MediaAsset
        ex3 = await client.post(
            f"/api/v1/video-projects/{proj_id}/exports",
            headers={"Authorization": f"Bearer {tok}"},
            json={"resolution": "720p", "fps": 30, "quality": "high", "filename": "final_cut.mp4"},
        )
        assert ex3.status_code == 202
        export_id_3 = uuid.UUID(ex3.json()["data"]["id"])

        monkeypatch.setattr(studio_renderer, "resolve_ffmpeg_bin", lambda: "ffmpeg")

        def _fake_subprocess_run(
            cmd: list[str], **kwargs: object
        ) -> subprocess.CompletedProcess[bytes]:
            out_path = Path(cmd[-1])
            out_path.write_bytes(b"FAKE_RENDERED_MP4_STREAM")
            return subprocess.CompletedProcess(cmd, 0, b"", b"")

        monkeypatch.setattr(studio_renderer.subprocess, "run", _fake_subprocess_run)
        await studio_renderer.run_video_export(db_session, export_id_3)

        st3 = await client.get(
            f"/api/v1/video-exports/{export_id_3}",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert st3.json()["data"]["status"] == "COMPLETED"
        assert st3.json()["data"]["progress"] == 100
        out_media_id = uuid.UUID(st3.json()["data"]["output_media_id"])

        dl = await client.get(
            f"/api/v1/video-exports/{export_id_3}/download",
            headers={"Authorization": f"Bearer {tok}"},
        )
        assert dl.status_code == 200
        assert dl.content == b"FAKE_RENDERED_MP4_STREAM"

        media_row = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == out_media_id))
        ).scalar_one()
        assert media_row.status == "READY"
    finally:
        get_settings.cache_clear()
