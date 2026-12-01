from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.models import SystemConfig

DEFAULT_SYSTEM_CONFIGS: dict[str, tuple[dict[str, Any], str]] = {
    "media.video.max_size_mb": ({"value": 250}, "Dung lượng video tối đa cho phép tải lên (MB)"),
    "media.video.max_duration_sec": ({"value": 180}, "Thời lượng video tối đa (giây)"),
    "media.video.max_height": ({"value": 1080}, "Độ phân giải chiều cao tối đa (px)"),
    "media.image.max_size_mb": ({"value": 20}, "Dung lượng mỗi ảnh tối đa (MB)"),
    "media.image.max_per_post": ({"value": 10}, "Số lượng ảnh tối đa mỗi bài đăng"),
    "ai.enabled": ({"value": True}, "Công tắc bật/tắt toàn bộ hệ thống AI"),
}


class PublicMediaLimits(BaseModel):
    video_max_size_mb: int
    video_max_duration_sec: int
    video_max_height: int
    image_max_size_mb: int
    image_max_per_post: int
    allowed_video_mimes: list[str]
    allowed_image_mimes: list[str]
    chunk_size_bytes: int


class SystemConfigService:
    """Service đọc cấu hình động từ PostgreSQL (có fallback về mặc định an toàn)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_int_value(self, key: str, default: int) -> int:
        stmt = select(SystemConfig.config_value_json).where(SystemConfig.config_key == key)
        result = await self._session.execute(stmt)
        raw = result.scalar_one_or_none()
        if isinstance(raw, dict) and isinstance(raw.get("value"), int):
            return int(raw["value"])
        return default

    async def get_public_media_limits(self) -> PublicMediaLimits:
        return PublicMediaLimits(
            video_max_size_mb=await self.get_int_value("media.video.max_size_mb", 250),
            video_max_duration_sec=await self.get_int_value("media.video.max_duration_sec", 180),
            video_max_height=await self.get_int_value("media.video.max_height", 1080),
            image_max_size_mb=await self.get_int_value("media.image.max_size_mb", 20),
            image_max_per_post=await self.get_int_value("media.image.max_per_post", 10),
            allowed_video_mimes=["video/mp4", "video/quicktime", "video/webm"],
            allowed_image_mimes=["image/jpeg", "image/png", "image/webp"],
            chunk_size_bytes=5 * 1024 * 1024,
        )
