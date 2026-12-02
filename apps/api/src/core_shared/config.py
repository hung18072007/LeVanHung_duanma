from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Cấu hình trung tâm cho VYRO Modular Monolith (đọc từ env)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "vyro-social"
    app_version: str = "0.1.0"
    api_prefix: str = "/api/v1"

    api_base_url: str = "http://localhost:8000"
    web_base_url: str = "http://localhost:3000"
    allowed_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )

    # Security & JWT
    jwt_algorithm: str = "HS256"
    jwt_secret_key: str = "dev-only-change-me-32-bytes-minimum-secret-key"
    jwt_issuer: str = "vyro-api"
    jwt_audience: str = "vyro-web"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30
    auth_max_failed_attempts: int = 5
    auth_lockout_minutes: int = 15

    # Database
    database_url: str = "postgresql+asyncpg://vyro:vyro_dev_password@localhost:5432/vyro_db"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # S3-Compatible Object Storage (MinIO / Cloudflare R2) hoặc Local Storage khi dev
    storage_backend: Literal["s3", "local"] = "local"
    local_storage_dir: str = "./local_storage"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "vyro_minio_admin"
    s3_secret_key: str = "vyro_minio_secret_123"
    s3_region: str = "auto"
    s3_quarantine_bucket: str = "vyro-quarantine"
    s3_public_bucket: str = "vyro-public"
    s3_private_bucket: str = "vyro-private"
    cdn_public_base_url: str = "http://127.0.0.1:8000/api/v1/media/files"

    # Media Processing, FFmpeg & Malware Scanning
    ffmpeg_path: str = ""
    ffprobe_path: str = ""
    ffmpeg_threads: int = 2
    ffmpeg_timeout_seconds: int = 150
    clamav_host: str = ""
    clamav_port: int = 3310
    media_fail_closed_on_missing_scanner: bool = False
    media_max_concurrent_uploads_per_user: int = 5

    # Google OAuth 2.0 (Optional until configured)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:3000/auth/callback"

    # Transactional Email (SMTP Optional; falls back to dev console/outbox)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "no-reply@vyro.social"
    smtp_use_tls: bool = True

    # AI / LLM Provider Abstraction (Prompt 09)
    llm_provider: Literal["rule_local", "vyro_local", "gemini", "openai", "anthropic", "ollama"] = (
        "vyro_local"
    )
    llm_default_model: str = "vyro-assistant-v1"
    ai_default_provider: str = ""
    ai_default_model: str = ""
    ai_max_output_tokens: int = 1200
    ai_request_timeout: float = 30.0
    ai_max_concurrent_requests: int = 3
    ai_daily_request_limit: int = 50
    ai_daily_user_limit: int = 50
    ai_monthly_budget_limit: float = 100.0
    gemini_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    ollama_base_url: str = ""
    ollama_model: str = "llama3.1"

    # Autonomous AI Agent Platform (Prompt 10)
    ai_agent_max_steps: int = 12
    ai_agent_max_concurrent_tasks: int = 3
    ai_agent_task_timeout_seconds: int = 180
    ai_agent_max_budget_usd: float = 2.0
    ai_agent_approval_ttl_minutes: int = 60

    # Real-time Messaging, Notifications & Web Push (Prompt 11)
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:admin@vyro.social"
    ws_max_connections_per_user: int = 5
    messaging_rate_limit_per_minute: int = 40
    messaging_edit_window_minutes: int = 15
    messaging_unsend_window_minutes: int = 1440


@lru_cache
def get_settings() -> Settings:
    return Settings()
