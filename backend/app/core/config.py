"""Settings read from environment variables (see .env.example)."""

from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    api_base_url: str = "http://localhost:8000"
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/app"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "change-me-dev-only"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    sms_provider: str = "console"
    africastalking_username: str = ""
    africastalking_api_key: str = ""
    africastalking_sender_id: str = ""
    payment_provider: str = "simulated"
    payment_webhook_secret: str = ""
    maps_provider: str = "osm"
    osrm_url: str = ""
    google_maps_api_key: str = ""
    cloudinary_url: str = ""
    fcm_credentials_json: str = ""
    sentry_dsn: str = ""

    # Virtual try-on (ADR-016)
    tryon_provider: str = "fake"  # fake | gradio
    tryon_gradio_url: str = ""
    tryon_steps: int = 30
    tryon_timeout_seconds: int = 180
    tryon_hourly_limit: int = 10
    tryon_photo_dir: str = "private_uploads/tryon"  # not under upload_dir, so never served publicly

    mail_smtp_host: str = "mailpit"
    mail_smtp_port: int = 1025
    upload_dir: str = "uploads"
    cors_origins: str = (
        "http://localhost:5173,http://localhost:5174,http://localhost:5175,http://localhost:5176"
    )

    # Fallbacks only; the live values come from fee_configs (ADM-04).
    seller_response_minutes: int = 10
    payment_window_minutes: int = 10
    rider_offer_seconds: int = 45

    @field_validator("database_url")
    @classmethod
    def _psycopg_driver(cls, value: str) -> str:
        """Hosts hand out postgres:// URLs; SQLAlchemy needs the psycopg driver named."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def webhook_secret(self) -> str:
        return self.payment_webhook_secret or f"dev-webhook-{self.jwt_secret}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
