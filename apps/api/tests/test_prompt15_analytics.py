import csv
import io
import uuid
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.email_sender import email_sender
from core_shared.exceptions import RateLimitedError
from modules.analytics.aggregation import AnalyticsAggregationService
from modules.analytics.cache import analytics_cache
from modules.analytics.models import (
    AnalyticsAggregationJob,
    AnalyticsEvent,
    AnalyticsExportJob,
    AnalyticsIngestionError,
)
from modules.media_pipeline.models import MediaAsset
from modules.privacy_security.data_lifecycle import DataLifecycleService
from modules.privacy_security.models import AccountDeletionRequest
from modules.users_auth.models import User


@pytest.fixture(autouse=True)
def _clear_analytics_memory_cache() -> None:
    analytics_cache._memory.clear()


async def _register_verified(client: AsyncClient, prefix: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    username = f"{prefix}_{suffix}"
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": f"Creator {prefix}",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201, reg.text
    uid = str(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200, ver.text
    return {
        "user_id": uid,
        "token": str(ver.json()["data"]["access_token"]),
        "username": username,
        "email": email,
    }


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create_ready_asset(db_session: AsyncSession, owner_id: str, media_kind: str) -> str:
    ext = "mp4" if media_kind == "VIDEO" else "png"
    asset = MediaAsset(
        id=uuid.uuid4(),
        owner_id=uuid.UUID(owner_id),
        media_kind=media_kind,
        status="READY",
        visibility="PUBLIC",
        scan_status="CLEAN",
        original_filename=f"sample.{ext}",
        declared_mime="video/mp4" if media_kind == "VIDEO" else "image/png",
        detected_mime="video/mp4" if media_kind == "VIDEO" else "image/png",
        size_bytes=2048,
        duration_ms=10000 if media_kind == "VIDEO" else None,
        public_url=f"http://localhost/media/{uuid.uuid4()}.{ext}",
        thumbnail_url="http://localhost/media/thumb.jpg",
    )
    db_session.add(asset)
    await db_session.commit()
    return str(asset.id)


@pytest.mark.asyncio
async def test_analytics_event_validation_metadata_whitelist_and_error_logging(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _register_verified(client, "an_val_cr")
    viewer = await _register_verified(client, "an_val_vw")
    img_asset_id = await _create_ready_asset(db_session, creator["user_id"], "IMAGE")

    post_res = await client.post(
        "/api/v1/posts",
        headers=_auth(creator["token"]),
        json={
            "post_type": "IMAGE",
            "caption": "Ảnh sunset #photography",
            "visibility": "PUBLIC",
            "media_items": [{"media_id": img_asset_id}],
        },
    )
    assert post_res.status_code == 201, post_res.text
    post_id = post_res.json()["data"]["id"]

    future_ts = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    ingest = await client.post(
        "/api/v1/analytics/events",
        headers=_auth(viewer["token"]),
        json={
            "session_id": "sess_val_001",
            "events": [
                # 1. Valid image view with whitelisted + non-whitelisted metadata keys
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": post_id,
                    "surface": "FEED",
                    "watch_duration_ms": 2400,
                    "metadata": {
                        "position": 2,
                        "from_surface": "FEED",
                        "non_whitelisted_noise": "ignored",
                    },
                },
                # 2. Sensitive metadata blocked (access_token)
                {
                    "event_type": "CONTENT_IMPRESSION",
                    "content_id": post_id,
                    "surface": "FEED",
                    "metadata": {"access_token": "leak-secret"},
                },
                # 3. Missing creator_id on PROFILE_VISIT
                {
                    "event_type": "PROFILE_VISIT",
                    "surface": "PROFILE",
                },
                # 4. Out-of-bounds future timestamp (> 1 hour ahead)
                {
                    "event_type": "CONTENT_CLICK",
                    "content_id": post_id,
                    "occurred_at": future_ts,
                },
            ],
        },
    )
    assert ingest.status_code == 200, ingest.text
    payload = ingest.json()["data"]
    assert payload["accepted"] == 1
    assert payload["rejected"] == 3
    assert payload["valid_views_counted"] == 1
    assert len(payload["rejected_reasons"]) == 3

    saved_ev = (
        await db_session.execute(
            select(AnalyticsEvent).where(
                AnalyticsEvent.content_id == uuid.UUID(post_id),
                AnalyticsEvent.event_type == "CONTENT_VIEW",
            )
        )
    ).scalar_one()
    assert saved_ev.metadata_json == {"position": 2, "from_surface": "FEED"}
    assert "non_whitelisted_noise" not in saved_ev.metadata_json

    err_rows = (await db_session.execute(select(AnalyticsIngestionError))).scalars().all()
    assert len(err_rows) == 3
    codes = {r.error_code for r in err_rows}
    assert "SENSITIVE_METADATA_REJECTED" in codes
    assert "MISSING_CREATOR_ID" in codes
    assert "INVALID_TIMESTAMP" in codes


@pytest.mark.asyncio
async def test_view_counting_rules_dedup_rewatch_and_video_retention(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _register_verified(client, "an_vid_cr")
    viewer_1 = await _register_verified(client, "an_vid_v1")
    viewer_2 = await _register_verified(client, "an_vid_v2")
    vid_asset_id = await _create_ready_asset(db_session, creator["user_id"], "VIDEO")

    video_post = await client.post(
        "/api/v1/posts",
        headers=_auth(creator["token"]),
        json={
            "post_type": "VIDEO",
            "caption": "Video dance tutorial #vyro",
            "visibility": "PUBLIC",
            "media_items": [{"media_id": vid_asset_id}],
        },
    )
    assert video_post.status_code == 201, video_post.text
    vid_id = video_post.json()["data"]["id"]

    # Viewer 1: 0ms render & 900ms bounce must NOT count as valid views
    # Viewer 1 then sends >=3000ms CONTENT_VIEW twice inside 5 min -> second is deduplicated!
    # Plus explicit VIDEO_REWATCH & retention milestones
    r1 = await client.post(
        "/api/v1/analytics/events",
        headers=_auth(viewer_1["token"]),
        json={
            "session_id": "sess_v1_aaa",
            "events": [
                {
                    "event_type": "CONTENT_IMPRESSION",
                    "content_id": vid_id,
                    "surface": "FEED",
                },
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "watch_duration_ms": 900,
                    "video_duration_ms": 10000,
                },
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "watch_duration_ms": 5000,
                    "video_duration_ms": 10000,
                    "completion_rate": 0.5,
                },
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "watch_duration_ms": 5000,
                    "video_duration_ms": 10000,
                },
                {
                    "event_type": "VIDEO_COMPLETION",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "watch_duration_ms": 10000,
                    "video_duration_ms": 10000,
                    "completion_rate": 1.0,
                },
                {
                    "event_type": "VIDEO_REWATCH",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "dedup_key": f"rewatch:{vid_id}:1",
                },
                {
                    "event_type": "VIDEO_REWATCH",
                    "content_id": vid_id,
                    "surface": "FEED",
                    "dedup_key": f"rewatch:{vid_id}:1",
                },
            ],
        },
    )
    assert r1.status_code == 200, r1.text
    d1 = r1.json()["data"]
    assert d1["accepted"] == 5
    assert d1["deduplicated"] == 2
    assert d1["valid_views_counted"] == 1

    # Viewer 2 watches 8000ms from EXPLORE + likes & bookmarks the video
    r2 = await client.post(
        "/api/v1/analytics/events",
        headers=_auth(viewer_2["token"]),
        json={
            "session_id": "sess_v2_bbb",
            "events": [
                {
                    "event_type": "CONTENT_IMPRESSION",
                    "content_id": vid_id,
                    "surface": "EXPLORE",
                },
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": vid_id,
                    "surface": "EXPLORE",
                    "watch_duration_ms": 8000,
                    "video_duration_ms": 10000,
                    "completion_rate": 0.8,
                },
            ],
        },
    )
    assert r2.status_code == 200, r2.text
    like_res = await client.post(f"/api/v1/posts/{vid_id}/like", headers=_auth(viewer_1["token"]))
    assert like_res.status_code == 200
    bm_res = await client.post(f"/api/v1/posts/{vid_id}/bookmark", headers=_auth(viewer_2["token"]))
    assert bm_res.status_code == 200

    # Rollup once & twice to verify idempotency (never double-counts)
    ru1 = await client.post(
        "/api/v1/creator/analytics/rollup?days=7", headers=_auth(creator["token"])
    )
    assert ru1.status_code == 200, ru1.text
    ru2 = await client.post(
        "/api/v1/creator/analytics/rollup?days=7", headers=_auth(creator["token"])
    )
    assert ru2.status_code == 200, ru2.text

    ov = await client.get(
        "/api/v1/creator/analytics/overview?range=7d&refresh=true",
        headers=_auth(creator["token"]),
    )
    assert ov.status_code == 200, ov.text
    summary = ov.json()["data"]["summary"]
    assert summary["views"] == 2
    assert summary["unique_viewers"] == 2
    assert summary["impressions"] == 2
    assert summary["likes"] == 1
    assert summary["saves"] == 1
    assert summary["rewatch_rate"] == pytest.approx(0.5, abs=0.05)
    assert summary["total_engagement"] == 2
    assert summary["engagement_rate"] == 1.0  # 2 engagements / 2 views
    assert summary["published_content_count"] == 1

    # Content detail: retention milestones & surface breakdown
    detail_res = await client.get(
        f"/api/v1/creator/analytics/content/{vid_id}?range=7d",
        headers=_auth(creator["token"]),
    )
    assert detail_res.status_code == 200, detail_res.text
    detail = detail_res.json()["data"]
    assert detail["content"]["views"] == 2
    assert detail["content"]["unique_viewers"] == 2
    assert detail["content"]["rewatch_rate"] == pytest.approx(0.5, abs=0.05)
    assert len(detail["retention_milestones"]) == 4
    surfaces = {s["surface"]: s["views"] for s in detail["surface_breakdown"]}
    assert surfaces["FEED"] == 1
    assert surfaces["EXPLORE"] == 1


@pytest.mark.asyncio
async def test_creator_ownership_idor_csv_export_and_signature_verification(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator_a = await _register_verified(client, "an_own_a")
    creator_b = await _register_verified(client, "an_own_b")
    viewer = await _register_verified(client, "an_own_v")

    post_a = await client.post(
        "/api/v1/posts",
        headers=_auth(creator_a["token"]),
        json={"post_type": "TEXT", "caption": "Creator A exclusive post", "visibility": "PUBLIC"},
    )
    assert post_a.status_code == 201
    post_a_id = post_a.json()["data"]["id"]

    await client.post(
        "/api/v1/analytics/events",
        headers=_auth(viewer["token"]),
        json={
            "events": [
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": post_a_id,
                    "surface": "FEED",
                    "metadata": {"tab": "detail"},
                }
            ]
        },
    )
    await client.post("/api/v1/creator/analytics/rollup?days=7", headers=_auth(creator_a["token"]))

    # IDOR check: Creator B cannot read Creator A's content analytics
    idor_detail = await client.get(
        f"/api/v1/creator/analytics/content/{post_a_id}",
        headers=_auth(creator_b["token"]),
    )
    assert idor_detail.status_code == 403, idor_detail.text
    assert idor_detail.json()["error"]["code"] == "FORBIDDEN_ANALYTICS_ACCESS"

    # Creator A exports CSV
    exp_res = await client.post(
        "/api/v1/creator/analytics/export",
        headers=_auth(creator_a["token"]),
        json={"range_key": "7d"},
    )
    assert exp_res.status_code == 200, exp_res.text
    exp_data = exp_res.json()["data"]
    assert exp_data["status"] == "READY"
    assert exp_data["row_count"] >= 1
    parsed = urlparse(exp_data["download_url"])
    qs = parse_qs(parsed.query)
    dl_path = f"{parsed.path}?{parsed.query}"

    # IDOR check: Creator B cannot download Creator A's CSV export even with valid URL
    idor_dl = await client.get(dl_path, headers=_auth(creator_b["token"]))
    assert idor_dl.status_code == 403

    # Tampered signature rejected
    tampered = f"{parsed.path}?expires={qs['expires'][0]}&sig=bad_sig_0000"
    assert (await client.get(tampered, headers=_auth(creator_a["token"]))).status_code == 403

    # Valid download succeeds & strictly contains NO viewer PII
    ok_dl = await client.get(dl_path, headers=_auth(creator_a["token"]))
    assert ok_dl.status_code == 200
    assert "text/csv" in ok_dl.headers["content-type"]
    csv_text = ok_dl.text.lstrip("\ufeff")
    assert viewer["email"] not in csv_text
    assert viewer["username"] not in csv_text
    rows = list(csv.reader(io.StringIO(csv_text)))
    assert rows[0][0] == "content_id"
    assert any(post_a_id in row for row in rows[1:])


@pytest.mark.asyncio
async def test_date_ranges_granularities_content_sorting_and_audience_privacy(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _register_verified(client, "an_rng_cr")
    follower = await _register_verified(client, "an_rng_fl")
    stranger = await _register_verified(client, "an_rng_st")
    a1 = await _create_ready_asset(db_session, creator["user_id"], "VIDEO")
    a2 = await _create_ready_asset(db_session, creator["user_id"], "VIDEO")

    p1 = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(creator["token"]),
            json={
                "post_type": "VIDEO",
                "caption": "Top hit clip",
                "visibility": "PUBLIC",
                "media_items": [{"media_id": a1}],
            },
        )
    ).json()["data"]["id"]
    p2 = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(creator["token"]),
            json={
                "post_type": "VIDEO",
                "caption": "Niche clip",
                "visibility": "PUBLIC",
                "media_items": [{"media_id": a2}],
            },
        )
    ).json()["data"]["id"]

    # Follow + Profile visit + views from 2 distinct viewers
    assert (
        await client.post(
            f"/api/v1/users/{creator['user_id']}/follow",
            headers=_auth(follower["token"]),
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/users/{creator['username']}",
            headers=_auth(stranger["token"]),
        )
    ).status_code == 200

    for vw in (follower, stranger):
        await client.post(
            "/api/v1/analytics/events",
            headers=_auth(vw["token"]),
            json={
                "events": [
                    {
                        "event_type": "CONTENT_VIEW",
                        "content_id": p1,
                        "surface": "FEED",
                        "watch_duration_ms": 6000,
                        "video_duration_ms": 10000,
                    }
                ]
            },
        )
    await client.post(
        "/api/v1/analytics/events",
        headers=_auth(follower["token"]),
        json={
            "events": [
                {
                    "event_type": "CONTENT_VIEW",
                    "content_id": p2,
                    "surface": "PROFILE",
                    "watch_duration_ms": 3500,
                    "video_duration_ms": 10000,
                }
            ]
        },
    )
    await client.post("/api/v1/creator/analytics/rollup?days=30", headers=_auth(creator["token"]))

    # All 4 granularities work
    today = date.today().isoformat()
    for gran in ("hourly", "daily", "weekly", "monthly"):
        ts = await client.get(
            f"/api/v1/creator/analytics/timeseries?granularity={gran}&range=28d&tz_offset=420",
            headers=_auth(creator["token"]),
        )
        assert ts.status_code == 200, ts.text
        assert ts.json()["data"]["granularity"] == gran

    # Invalid custom range (> 366 days) rejected
    old_start = (date.today() - timedelta(days=400)).isoformat()
    bad_rng = await client.get(
        f"/api/v1/creator/analytics/overview?range=custom&start_date={old_start}&end_date={today}",
        headers=_auth(creator["token"]),
    )
    assert bad_rng.status_code == 422

    # Content sorting: top views lists p1 before p2; underperforming lists p2 before p1
    top_res = await client.get(
        "/api/v1/creator/analytics/content?range=28d&sort=views&type=VIDEO",
        headers=_auth(creator["token"]),
    )
    assert top_res.status_code == 200
    items = top_res.json()["data"]["items"]
    assert [i["id"] for i in items[:2]] == [p1, p2]

    under_res = await client.get(
        "/api/v1/creator/analytics/content?range=28d&sort=underperforming",
        headers=_auth(creator["token"]),
    )
    assert under_res.status_code == 200
    assert under_res.json()["data"]["items"][0]["id"] == p2

    # Audience insights: follower growth & hourly activity without sensitive demographic guessing
    aud_res = await client.get(
        "/api/v1/creator/analytics/audience?range=28d&tz_offset=420",
        headers=_auth(creator["token"]),
    )
    assert aud_res.status_code == 200, aud_res.text
    aud = aud_res.json()["data"]
    assert aud["followers_gained"] >= 1
    assert aud["total_followers"] == 1
    assert len(aud["hourly_activity"]) == 24
    assert "PII" in aud["privacy_notice"] or "tuổi" in aud["privacy_notice"]
    for forbidden_key in ("age", "gender", "location", "country", "city", "viewer_emails"):
        assert forbidden_key not in aud


@pytest.mark.asyncio
async def test_aggregation_job_retry_and_admin_platform_analytics_rbac(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = await _register_verified(client, "an_adm_usr")
    admin = await _register_verified(client, "an_adm_mgr")
    admin_row = (
        await db_session.execute(select(User).where(User.id == uuid.UUID(admin["user_id"])))
    ).scalar_one()
    admin_row.role = "ADMIN"
    await db_session.commit()

    # Non-admin denied 403
    assert (
        await client.get("/api/v1/admin/analytics/overview", headers=_auth(user["token"]))
    ).status_code == 403

    # Trigger an ingestion error so admin panel sees real pipeline error count
    await client.post(
        "/api/v1/analytics/events",
        headers=_auth(user["token"]),
        json={"events": [{"event_type": "PROFILE_VISIT", "surface": "FEED"}]},
    )

    # Verify job retry & permanent failure transition when aggregation core raises
    agg_svc = AnalyticsAggregationService(db_session)

    async def _boom(**_kwargs: object) -> int:
        raise RuntimeError("Transient aggregation DB timeout")

    monkeypatch.setattr(agg_svc, "_execute_creator_rollup_core", _boom)
    with pytest.raises(RuntimeError):
        await agg_svc.run_creator_rollup(uuid.UUID(user["user_id"]), attempts=1, max_attempts=3)
    with pytest.raises(RuntimeError):
        await agg_svc.run_creator_rollup(uuid.UUID(user["user_id"]), attempts=3, max_attempts=3)

    jobs = (await db_session.execute(select(AnalyticsAggregationJob))).scalars().all()
    statuses = {j.status for j in jobs}
    assert "RETRY_SCHEDULED" in statuses
    assert "FAILED" in statuses

    # Admin triggers platform rollup & fetches overview + jobs
    agg_res = await client.post(
        "/api/v1/admin/analytics/aggregate?days=14",
        headers=_auth(admin["token"]),
    )
    assert agg_res.status_code == 200, agg_res.text
    assert agg_res.json()["data"]["status"] == "COMPLETED"

    ov_res = await client.get(
        "/api/v1/admin/analytics/overview?days=14&refresh=true",
        headers=_auth(admin["token"]),
    )
    assert ov_res.status_code == 200, ov_res.text
    ov = ov_res.json()["data"]
    assert ov["ingestion_errors_count"] >= 1
    assert ov["failed_jobs_count"] >= 1
    assert len(ov["recent_jobs"]) >= 3


@pytest.mark.asyncio
async def test_analytics_event_ingestion_rate_limit(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    viewer = await _register_verified(client, "an_rl_vw")
    creator = await _register_verified(client, "an_rl_cr")

    async def _reject_rate_limit(*_args: object, **_kwargs: object) -> None:
        raise RateLimitedError(message="Quá nhiều sự kiện analytics, thử lại sau.")

    from core_shared.rate_limit import rate_limiter

    monkeypatch.setattr(rate_limiter, "check", _reject_rate_limit)
    res = await client.post(
        "/api/v1/analytics/events",
        headers=_auth(viewer["token"]),
        json={
            "events": [
                {
                    "event_type": "PROFILE_VISIT",
                    "creator_id": creator["user_id"],
                    "surface": "PROFILE",
                }
            ]
        },
    )
    assert res.status_code == 429


@pytest.mark.asyncio
async def test_privacy_deletion_anonymizes_events_and_retention_cleanup_purges_old_data(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _register_verified(client, "an_del_cr")
    victim = await _register_verified(client, "an_del_vw")
    victim_id = uuid.UUID(victim["user_id"])

    post_res = await client.post(
        "/api/v1/posts",
        headers=_auth(victim["token"]),
        json={"post_type": "TEXT", "caption": "Post before deletion", "visibility": "PUBLIC"},
    )
    post_id = uuid.UUID(post_res.json()["data"]["id"])

    # Ingest recent event by victim + old (>90d) event + expired analytics export job
    await client.post(
        "/api/v1/analytics/events",
        headers=_auth(victim["token"]),
        json={
            "session_id": "sess_victim_xyz",
            "events": [
                {
                    "event_type": "PROFILE_VISIT",
                    "creator_id": creator["user_id"],
                    "surface": "PROFILE",
                }
            ],
        },
    )
    await client.post(
        "/api/v1/creator/analytics/export",
        headers=_auth(victim["token"]),
        json={"range_key": "7d"},
    )

    old_event = AnalyticsEvent(
        id=uuid.uuid4(),
        event_type="CONTENT_IMPRESSION",
        user_id=None,
        content_id=post_id,
        creator_id=uuid.UUID(creator["user_id"]),
        session_id="old_anon_session",
        surface="FEED",
        occurred_at=datetime.now(UTC) - timedelta(days=120),
    )
    expired_export = AnalyticsExportJob(
        id=uuid.uuid4(),
        creator_id=uuid.UUID(creator["user_id"]),
        status="READY",
        range_key="7d",
        start_date=date.today() - timedelta(days=6),
        end_date=date.today(),
        row_count=1,
        expires_at=datetime.now(UTC) - timedelta(hours=2),
    )
    db_session.add_all([old_event, expired_export])
    await db_session.commit()

    # Retention cleanup removes >90d raw events & expires old export jobs
    lifecycle = DataLifecycleService(db_session)
    policies = await lifecycle.ensure_default_policies()
    assert any(p.policy_key == "analytics_raw_events" and p.retention_days == 90 for p in policies)
    await lifecycle.run_retention_cleanup(actor_id=uuid.UUID(creator["user_id"]))

    assert (
        await db_session.execute(select(AnalyticsEvent).where(AnalyticsEvent.id == old_event.id))
    ).scalar_one_or_none() is None
    refreshed_exp = (
        await db_session.execute(
            select(AnalyticsExportJob).where(AnalyticsExportJob.id == expired_export.id)
        )
    ).scalar_one()
    assert refreshed_exp.status == "EXPIRED"

    # Account deletion anonymizes victim's events and removes victim's analytics exports
    now = datetime.now(UTC)
    del_req = AccountDeletionRequest(
        id=uuid.uuid4(),
        user_id=victim_id,
        status="GRACE_PERIOD",
        reason="Test analytics anonymization",
        reauthenticated_at=now,
        grace_period_ends_at=now,
    )
    db_session.add(del_req)
    await db_session.commit()
    await lifecycle.execute_account_deletion(del_req.id, actor_id=victim_id)

    anonymized_evs = (
        (
            await db_session.execute(
                select(AnalyticsEvent).where(
                    AnalyticsEvent.creator_id == uuid.UUID(creator["user_id"]),
                    AnalyticsEvent.event_type == "PROFILE_VISIT",
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(anonymized_evs) >= 1
    assert all(e.user_id is None and e.session_id == "anonymized" for e in anonymized_evs)
    victim_exports = (
        (
            await db_session.execute(
                select(AnalyticsExportJob).where(AnalyticsExportJob.creator_id == victim_id)
            )
        )
        .scalars()
        .all()
    )
    assert all(e.status == "DELETED" for e in victim_exports)
