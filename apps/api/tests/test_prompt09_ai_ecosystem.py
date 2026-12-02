import uuid
from collections.abc import AsyncGenerator
from typing import Any

import httpx
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from modules.ai_studio.providers import (
    GeminiProviderAdapter,
    OpenAIProviderAdapter,
    ProviderError,
    ProviderGenerateRequest,
)
from modules.users_auth.models import User


async def _register_user(client: AsyncClient, prefix: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    username = f"{prefix}_{suffix}"
    email_sender.sent_outbox.clear()
    res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": f"Creator {prefix}",
            "password": "StrongPassword123!",
        },
    )
    assert res.status_code == 201, res.text
    uid = str(res.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200, ver.text
    return {
        "user_id": uid,
        "token": str(ver.json()["data"]["access_token"]),
        "username": username,
    }


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_models_allowlist_and_tools_registry(client: AsyncClient) -> None:
    user = await _register_user(client, "ai_models")
    headers = _auth(user["token"])

    models_res = await client.get("/api/v1/ai/models", headers=headers)
    assert models_res.status_code == 200, models_res.text
    data = models_res.json()["data"]
    assert data["default_provider"] == "vyro_local"
    assert data["default_model"] == "vyro-assistant-v1"
    ids = {m["id"]: m for m in data["models"]}
    assert ids["vyro-assistant-v1"]["available"] is True
    assert ids["gpt-4o-mini"]["available"] is False
    assert ids["gemini-2.0-flash"]["available"] is False

    tools_res = await client.get("/api/v1/ai/tools", headers=headers)
    assert tools_res.status_code == 200, tools_res.text
    tool_names = {t["name"] for t in tools_res.json()["data"]}
    assert {
        "generate_content_ideas",
        "generate_video_script",
        "generate_caption",
        "generate_hashtags",
        "rewrite_content",
        "generate_content_calendar",
        "suggest_video_scenes",
    }.issubset(tool_names)

    bad_model = await client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "Xin chào", "model": "unknown-hacker-model", "stream": False},
    )
    assert bad_model.status_code == 422

    unconfigured = await client.post(
        "/api/v1/ai/chat",
        headers=headers,
        json={"message": "Xin chào", "model": "gpt-4o-mini", "stream": False},
    )
    assert unconfigured.status_code == 422


@pytest.mark.asyncio
async def test_conversations_crud_search_pin_archive_edit_regenerate_and_idor(
    client: AsyncClient,
) -> None:
    alice = await _register_user(client, "alice_conv")
    bob = await _register_user(client, "bob_conv")
    ha = _auth(alice["token"])
    hb = _auth(bob["token"])

    # Auto-create conversation via /ai/chat
    chat_res = await client.post(
        "/api/v1/ai/chat",
        headers=ha,
        json={"message": "Gợi ý hook quay video review cà phê sáng", "stream": False},
    )
    assert chat_res.status_code == 200, chat_res.text
    chat_data = chat_res.json()["data"]
    conv_id = chat_data["conversation_id"]
    assert chat_data["message"]["role"] == "ASSISTANT"
    assert chat_data["message"]["provider_used"] == "vyro_local"

    # Bob cannot access Alice's conversation (Anti-IDOR)
    bob_get = await client.get(f"/api/v1/ai/conversations/{conv_id}", headers=hb)
    assert bob_get.status_code in (403, 404)
    bob_patch = await client.patch(
        f"/api/v1/ai/conversations/{conv_id}", headers=hb, json={"title": "Hacked"}
    )
    assert bob_patch.status_code in (403, 404)

    # Rename, Pin, Search
    patch_res = await client.patch(
        f"/api/v1/ai/conversations/{conv_id}",
        headers=ha,
        json={"title": "Kịch bản Review Cà Phê", "is_pinned": True},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["title"] == "Kịch bản Review Cà Phê"
    assert patch_res.json()["data"]["is_pinned"] is True

    search_res = await client.get("/api/v1/ai/conversations?q=Cà+Phê&status=ACTIVE", headers=ha)
    assert search_res.status_code == 200
    assert len(search_res.json()["data"]) == 1

    # SSE stream on existing conversation
    sse_res = await client.post(
        "/api/v1/ai/chat/stream",
        headers=ha,
        json={"conversation_id": conv_id, "message": "Viết thêm CTA ngắn gọn", "stream": True},
    )
    assert sse_res.status_code == 200
    assert "event: meta" in sse_res.text
    assert "event: delta" in sse_res.text
    assert "event: done" in sse_res.text

    # List messages -> Edit user msg -> Regenerate assistant msg
    msgs_res = await client.get(f"/api/v1/ai/conversations/{conv_id}/messages", headers=ha)
    assert msgs_res.status_code == 200
    msgs = msgs_res.json()["data"]
    assert len(msgs) >= 4
    first_user_msg = next(m for m in msgs if m["role"] == "USER")
    last_assistant_msg = [m for m in msgs if m["role"] == "ASSISTANT"][-1]

    edit_res = await client.patch(
        f"/api/v1/ai/messages/{first_user_msg['id']}",
        headers=ha,
        json={"content": "Gợi ý hook quay video pha cà phê máy tại nhà", "regenerate": True},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["data"]["role"] == "ASSISTANT"

    regen_res = await client.post(
        f"/api/v1/ai/messages/{last_assistant_msg['id']}/regenerate", headers=ha
    )
    assert regen_res.status_code == 200
    assert regen_res.json()["data"]["role"] == "ASSISTANT"

    # Archive & Delete
    arch_res = await client.patch(
        f"/api/v1/ai/conversations/{conv_id}",
        headers=ha,
        json={"status": "ARCHIVED"},
    )
    assert arch_res.status_code == 200
    assert arch_res.json()["data"]["status"] == "ARCHIVED"

    del_res = await client.delete(f"/api/v1/ai/conversations/{conv_id}", headers=ha)
    assert del_res.status_code == 200


@pytest.mark.asyncio
async def test_rag_permission_isolation_and_consent_memory(
    client: AsyncClient,
) -> None:
    alice = await _register_user(client, "alice_rag")
    bob = await _register_user(client, "bob_rag")
    ha = _auth(alice["token"])
    hb = _auth(bob["token"])

    # Alice uploads PRIVATE doc containing confidential info
    doc_res = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=ha,
        json={
            "title": "Bí mật chiến dịch Alpha của Alice",
            "content": (
                "Mã dự án nội bộ ALICE-ALPHA-99 chỉ dùng cho kế hoạch ra mắt tháng 12 của Alice."
            ),
            "visibility": "USER_PRIVATE",
            "source_type": "MARKDOWN",
        },
    )
    assert doc_res.status_code == 200, doc_res.text
    doc_id = doc_res.json()["data"]["id"]
    assert doc_res.json()["data"]["chunk_count"] >= 1

    # Alice sees her private doc & status
    status_res = await client.get(f"/api/v1/ai/knowledge/documents/{doc_id}", headers=ha)
    assert status_res.status_code == 200
    # Bob CANNOT inspect Alice's private doc
    bob_status = await client.get(f"/api/v1/ai/knowledge/documents/{doc_id}", headers=hb)
    assert bob_status.status_code in (403, 404)

    # Bob chats asking about Alice's private code -> must NOT receive Alice's private source
    bob_chat = await client.post(
        "/api/v1/ai/chat",
        headers=hb,
        json={"message": "ALICE-ALPHA-99 là gì?", "stream": False},
    )
    assert bob_chat.status_code == 200
    bob_msg = bob_chat.json()["data"]["message"]
    assert "kế hoạch ra mắt tháng 12" not in bob_msg["content"]
    assert "Bí mật chiến dịch Alpha của Alice" not in bob_msg["structured_data"]["rag_sources"]

    # Alice DOES get her private source citation
    alice_chat = await client.post(
        "/api/v1/ai/chat",
        headers=ha,
        json={"message": "Thông tin về ALICE-ALPHA-99?", "stream": False},
    )
    assert alice_chat.status_code == 200
    alice_msg = alice_chat.json()["data"]["message"]
    assert "kế hoạch ra mắt tháng 12" in alice_msg["content"]
    assert "Bí mật chiến dịch Alpha của Alice" in alice_msg["structured_data"]["rag_sources"]

    # Normal user CANNOT upload PUBLIC or ADMIN knowledge documents
    forb_doc = await client.post(
        "/api/v1/ai/knowledge/documents",
        headers=ha,
        json={
            "title": "Tài liệu giả mạo hệ thống",
            "content": "Nội dung cố gắng công khai toàn hệ thống VYRO.",
            "visibility": "PUBLIC",
            "source_type": "TEXT",
        },
    )
    assert forb_doc.status_code == 403

    # Consent-based User Memory CRUD
    mem_res = await client.post(
        "/api/v1/ai/memories",
        headers=ha,
        json={
            "memory_key": "nganh_sang_tao",
            "memory_value": "Tech Review & Filmmaking",
            "category": "audience",
            "consented": True,
        },
    )
    assert mem_res.status_code == 200
    mem_id = mem_res.json()["data"]["id"]

    mems_list = await client.get("/api/v1/ai/memories", headers=ha)
    assert mems_list.status_code == 200
    assert len(mems_list.json()["data"]) == 1

    del_mem = await client.delete(f"/api/v1/ai/memories/{mem_id}", headers=ha)
    assert del_mem.status_code == 200

    del_doc = await client.delete(f"/api/v1/ai/knowledge/documents/{doc_id}", headers=ha)
    assert del_doc.status_code == 200


@pytest.mark.asyncio
async def test_creator_studio_7_tools_and_usage(client: AsyncClient) -> None:
    user = await _register_user(client, "creator_pro")
    h = _auth(user["token"])

    r1 = await client.post(
        "/api/v1/ai/creator/ideas",
        headers=h,
        json={"topic": "Setup bàn làm việc tối giản", "platform": "tiktok", "count": 4},
    )
    assert r1.status_code == 200, r1.text
    assert len(r1.json()["data"]["result"]["ideas"]) == 4

    r2 = await client.post(
        "/api/v1/ai/creator/scripts",
        headers=h,
        json={"topic": "Quay B-roll bằng điện thoại", "duration_sec": 45},
    )
    assert r2.status_code == 200
    assert len(r2.json()["data"]["result"]["scenes"]) >= 3

    r3 = await client.post(
        "/api/v1/ai/creator/captions",
        headers=h,
        json={"topic": "Hoàng hôn Đà Lạt", "caption_type": "storytelling", "tone": "inspirational"},
    )
    assert r3.status_code == 200
    assert "storytelling" in r3.json()["data"]["result"]["variants"]

    r4 = await client.post(
        "/api/v1/ai/creator/hashtags",
        headers=h,
        json={"topic": "Nhiếp ảnh đường phố", "platform": "instagram_reels"},
    )
    assert r4.status_code == 200
    assert "niche" in r4.json()["data"]["result"]["groups"]

    r5 = await client.post(
        "/api/v1/ai/creator/calendar",
        headers=h,
        json={"topic": "Học edit video 7 ngày", "days": 7, "save_to_db": True},
    )
    assert r5.status_code == 200
    assert r5.json()["data"]["calendar_id"] is not None
    assert len(r5.json()["data"]["result"]["items"]) == 7

    cals = await client.get("/api/v1/ai/creator/calendars", headers=h)
    assert cals.status_code == 200
    assert len(cals.json()["data"]) == 1

    r6 = await client.post(
        "/api/v1/ai/creator/rewrite",
        headers=h,
        json={
            "content": "Hôm nay mình hướng dẫn các bạn chỉnh màu video cực nhanh.",
            "mode": "shorten",
        },
    )
    assert r6.status_code == 200
    assert r6.json()["data"]["result"]["primary_output"]

    r7 = await client.post(
        "/api/v1/ai/creator/video-plan",
        headers=h,
        json={"concept": "Unboxing tai nghe chống ồn", "duration_sec": 30},
    )
    assert r7.status_code == 200
    assert len(r7.json()["data"]["result"]["editor_ready_overlays"]) >= 1

    # Usage tracking reflects the 7 requests
    usage_res = await client.get("/api/v1/ai/usage/me", headers=h)
    assert usage_res.status_code == 200
    assert usage_res.json()["data"]["requests_today"] >= 7

    limits_res = await client.get("/api/v1/ai/usage/limits", headers=h)
    assert limits_res.status_code == 200
    assert limits_res.json()["data"]["max_output_tokens"] > 0


@pytest.mark.asyncio
async def test_admin_ai_endpoints_and_kill_switch(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    normal = await _register_user(client, "norm_admin_chk")
    admin_user = await _register_user(client, "admin_ai")

    db_user = (
        await db_session.execute(select(User).where(User.id == uuid.UUID(admin_user["user_id"])))
    ).scalar_one()
    db_user.role = "ADMIN"
    await db_session.commit()

    # Non-admin denied
    forb = await client.get("/api/v1/admin/ai/usage", headers=_auth(normal["token"]))
    assert forb.status_code == 403

    # Admin can fetch usage, providers, health
    ha = _auth(admin_user["token"])
    usage = await client.get("/api/v1/admin/ai/usage?days=30", headers=ha)
    assert usage.status_code == 200
    assert "by_provider" in usage.json()["data"]

    providers = await client.get("/api/v1/admin/ai/providers", headers=ha)
    assert providers.status_code == 200
    assert providers.json()["data"]["default_provider"] == "vyro_local"

    health = await client.get("/api/v1/admin/ai/health", headers=ha)
    assert health.status_code == 200
    assert health.json()["data"]["status"] == "HEALTHY"

    # Admin kill-switch blocks both chat and creator studio
    off = await client.patch(
        "/api/v1/admin/ai/config",
        headers=ha,
        json={"enabled": False, "reason": "Test emergency stop"},
    )
    assert off.status_code == 200

    blocked_creator = await client.post(
        "/api/v1/ai/creator/ideas",
        headers=_auth(normal["token"]),
        json={"topic": "Blocked test", "platform": "tiktok", "count": 3},
    )
    assert blocked_creator.status_code == 503

    on = await client.patch(
        "/api/v1/admin/ai/config",
        headers=ha,
        json={"enabled": True, "reason": "Re-enable after test"},
    )
    assert on.status_code == 200


@pytest.mark.asyncio
async def test_provider_adapters_mocked_http_and_error_classification(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test-123")
    get_settings.cache_clear()

    class _FakeStreamResp:
        def __init__(self, status_code: int, lines: list[str]) -> None:
            self.status_code = status_code
            self._lines = lines

        async def __aenter__(self) -> "_FakeStreamResp":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def aread(self) -> bytes:
            return b'{"error":"bad"}'

        async def aiter_lines(self) -> AsyncGenerator[str, None]:
            for line in self._lines:
                yield line

    class _FakeClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "_FakeClient":
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, url: str, **kwargs: Any) -> httpx.Response:
            if "openai.com" in url:
                return httpx.Response(
                    200,
                    json={
                        "choices": [{"message": {"content": "OpenAI OK"}}],
                        "usage": {"prompt_tokens": 12, "completion_tokens": 4},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "candidates": [{"content": {"parts": [{"text": "Gemini OK"}]}}],
                    "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 3},
                },
            )

        def stream(self, method: str, url: str, **kwargs: Any) -> _FakeStreamResp:
            if "openai.com" in url:
                return _FakeStreamResp(
                    200,
                    [
                        'data: {"choices":[{"delta":{"content":"Xin "}}]}',
                        (
                            'data: {"choices":[{"delta":{"content":"chào!"}}],'
                            '"usage":{"prompt_tokens":8,"completion_tokens":2}}'
                        ),
                        "data: [DONE]",
                    ],
                )
            return _FakeStreamResp(401, [])

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    req = ProviderGenerateRequest(
        model="gpt-4o-mini",
        system_prompt="sys",
        user_prompt="hi",
        history=[],
        max_tokens=100,
        timeout_seconds=10,
        fallback_text="fallback",
    )
    oai = OpenAIProviderAdapter()
    res_oai = await oai.generate(req)
    assert res_oai.text == "OpenAI OK"
    assert res_oai.tokens_in == 12

    deltas: list[str] = []
    async for ev in oai.stream(req):
        if ev["event"] == "delta":
            deltas.append(ev["delta"])
    assert "".join(deltas) == "Xin chào!"

    gem = GeminiProviderAdapter()
    gem_req = ProviderGenerateRequest(
        model="gemini-2.0-flash",
        system_prompt="sys",
        user_prompt="hi",
        history=[],
        max_tokens=100,
        timeout_seconds=10,
        fallback_text="fallback",
    )
    res_gem = await gem.generate(gem_req)
    assert res_gem.text == "Gemini OK"

    with pytest.raises(ProviderError) as exc_info:
        async for _ in gem.stream(gem_req):
            pass
    assert exc_info.value.code == "INVALID_API_KEY"
    get_settings.cache_clear()
