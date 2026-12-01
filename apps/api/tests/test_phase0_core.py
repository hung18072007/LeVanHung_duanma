import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, InProcessEventBus
from core_shared.models import SystemConfig


async def test_liveness_and_security_headers(client: AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "alive"
    assert body["data"]["service"] == "vyro-social"
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


async def test_readiness_probe_healthy(client: AsyncClient) -> None:
    response = await client.get("/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["status"] == "ready"
    assert body["data"]["database"] == "up"
    assert body["data"]["redis"] == "up"


async def test_prometheus_metrics_endpoint(client: AsyncClient) -> None:
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "vyro_app_info" in response.text


async def test_public_media_limits_defaults_and_override(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    # Kiểm tra mặc định khi chưa có bản ghi cấu hình
    res_default = await client.get("/api/v1/system/public-config")
    assert res_default.status_code == 200
    data = res_default.json()["data"]
    assert data["video_max_size_mb"] == 250
    assert data["video_max_duration_sec"] == 180
    assert data["video_max_height"] == 1080
    assert data["image_max_size_mb"] == 20
    assert data["image_max_per_post"] == 10

    # Cập nhật cấu hình động trong DB
    db_session.add(
        SystemConfig(
            config_key="media.video.max_size_mb",
            config_value_json={"value": 300},
            description="Test override",
        )
    )
    await db_session.commit()

    res_updated = await client.get("/api/v1/system/public-config")
    assert res_updated.status_code == 200
    assert res_updated.json()["data"]["video_max_size_mb"] == 300


async def test_uuid7_is_version_7_and_monotonic() -> None:
    first = generate_uuid7()
    time.sleep(0.002)
    second = generate_uuid7()
    assert first.version == 7
    assert second.version == 7
    assert first < second


async def test_event_bus_publishes_to_subscribers() -> None:
    bus = InProcessEventBus()
    received: list[str] = []

    async def handler(event: DomainEvent) -> None:
        received.append(f"{event.event_name}:{event.payload['id']}")

    bus.subscribe("phase0.ping", handler)
    await bus.publish(DomainEvent(event_name="phase0.ping", payload={"id": "42"}))
    assert received == ["phase0.ping:42"]


def test_alembic_upgrade_and_downgrade_sqlite(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "alembic_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_file.as_posix()}")

    # Clear cached settings so Alembic picks up temp DB
    from core_shared.config import get_settings

    get_settings.cache_clear()
    try:
        api_root = Path(__file__).resolve().parents[1]
        cfg = Config(str(api_root / "alembic.ini"))
        cfg.set_main_option("script_location", str(api_root / "alembic"))

        command.upgrade(cfg, "head")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    finally:
        get_settings.cache_clear()
