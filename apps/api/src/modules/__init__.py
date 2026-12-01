"""
Module Registry & Boundary Definitions cho VYRO Modular Monolith.

Các module nghiệp vụ (`users_auth`, `media_pipeline`, `studio`, `social_feed`,
`messaging`, `notifications`, `ai_studio`, `creator_economy`, `admin_panel`)
sẽ được kích hoạt lần lượt từ Phase 1 đến Phase 6 theo ROADMAP.md.
"""

REGISTERED_BOUNDED_CONTEXTS: tuple[str, ...] = (
    "system_configs",
    "users_auth",
    "media_pipeline",
    "studio",
    "social_feed",
    "messaging",
    "notifications",
    "ai_studio",
    "creator_economy",
    "admin_panel",
)
