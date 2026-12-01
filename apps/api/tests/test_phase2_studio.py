import uuid

from httpx import AsyncClient

from core_shared.email_sender import email_sender


async def _create_active_user(
    client: AsyncClient, *, email: str, username: str, display_name: str
) -> str:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "StrongPass123",
        },
    )
    assert reg.status_code == 201
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200
    return str(ver.json()["data"]["access_token"])


async def test_studio_templates_and_project_crud(client: AsyncClient) -> None:
    token = await _create_active_user(
        client, email="st1@vyro.social", username="studio_u1", display_name="Studio User"
    )
    other_token = await _create_active_user(
        client, email="st2@vyro.social", username="studio_u2", display_name="Other User"
    )

    create_res = await client.post(
        "/api/v1/studio/projects",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "project_type": "VIDEO",
            "title": "Vlog Sài Gòn",
            "aspect_ratio": "9:16",
            "timeline_json": {
                "tracks_video": [
                    {
                        "clip_id": "clip-1",
                        "start_ms": 0,
                        "end_ms": 4000,
                        "trim_in_ms": 0,
                        "speed": 1.5,
                        "volume": 0.8,
                        "transition": "fade",
                        "filter_preset": "obsidian",
                    }
                ],
                "tracks_audio": [
                    {
                        "clip_id": "aud-1",
                        "title": "Lofi Beat",
                        "start_ms": 0,
                        "end_ms": 4000,
                        "volume": 0.6,
                    }
                ],
                "overlays": [
                    {
                        "overlay_id": "txt-1",
                        "kind": "TEXT",
                        "content": "Chào buổi sáng!",
                        "start_ms": 500,
                        "end_ms": 3500,
                    }
                ],
                "filter_preset": "obsidian",
            },
        },
    )
    assert create_res.status_code == 201, create_res.text
    proj_id = create_res.json()["data"]["id"]

    # Anti-IDOR: người khác không đọc được bản nháp
    forbidden = await client.get(
        f"/api/v1/studio/projects/{proj_id}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert forbidden.status_code == 403

    upd = await client.patch(
        f"/api/v1/studio/projects/{proj_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"title": "Vlog Sài Gòn v2"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["title"] == "Vlog Sài Gòn v2"

    ren = await client.post(
        f"/api/v1/studio/projects/{proj_id}/render",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert ren.status_code == 202
    assert ren.json()["data"]["render_status"] == "RENDERING"
    assert uuid.UUID(ren.json()["data"]["output_media_id"])


async def test_studio_timeline_rejects_over_180s(client: AsyncClient) -> None:
    token = await _create_active_user(
        client, email="st3@vyro.social", username="studio_u3", display_name="Studio 3"
    )
    bad = await client.post(
        "/api/v1/studio/projects",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "project_type": "VIDEO",
            "title": "Too long",
            "aspect_ratio": "9:16",
            "timeline_json": {"tracks_video": [{"clip_id": "c1", "start_ms": 0, "end_ms": 185000}]},
        },
    )
    assert bad.status_code == 422

    tmpl_res = await client.get("/api/v1/studio/templates")
    assert tmpl_res.status_code == 200
