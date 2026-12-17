from functools import lru_cache
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    APP_NAME: str = "TandZ CMS & Website Backend"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_PREFIX: str = "/api"
    CORS_ORIGINS: str = "https://tandz.vercel.app,https://tzbuildingcy.com,https://www.tzbuildingcy.com,http://localhost:3000,http://localhost:5173,http://127.0.0.1:5500"
    PUBLIC_SITE_URL: str = "https://example.com"
    BACKEND_PUBLIC_URL: str = "http://localhost:8000"

    # Single-credential CMS Auth
    CMS_ADMIN_USERNAME: str = "admin"
    CMS_ADMIN_PASSWORD: str = "change-me-before-production"
    CMS_ADMIN_PASSWORD_HASH: str = ""
    JWT_SECRET_KEY: str = "dev-insecure-secret-change-me"
    JWT_EXPIRE_HOURS: int = 24
    AUTH_COOKIE_NAME: str = "tandz_cms_session"
    AUTH_COOKIE_SECURE: bool = False

    # Supabase
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_PUBLISHABLE_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_SECRET_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "cms-media"
    MAX_IMAGE_SIZE_MB: int = 50
    MAX_VIDEO_SIZE_MB: int = 1024

    # Resend Email
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "TandZ <noreply@yourdomain.com>"
    RESEND_REPLY_TO_EMAIL: str = "hello@yourdomain.com"
    CLIENT_NOTIFICATION_EMAIL: str = "client@yourdomain.com"
    BRAND_NAME: str = "TandZ"
    SUPPORT_EMAIL: str = "hello@yourdomain.com"

    @field_validator("SUPABASE_URL", "PUBLIC_SITE_URL", "BACKEND_PUBLIC_URL")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @property
    def cors_origins_list(self) -> List[str]:
        if self.CORS_ORIGINS.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def effective_supabase_secret_key(self) -> str:
        return (self.SUPABASE_SECRET_KEY or self.SUPABASE_SERVICE_ROLE_KEY).strip()

    @property
    def effective_supabase_publishable_key(self) -> str:
        return (self.SUPABASE_PUBLISHABLE_KEY or self.SUPABASE_ANON_KEY).strip()

    @property
    def supabase_configured(self) -> bool:
        return bool(self.SUPABASE_URL and self.effective_supabase_secret_key)

    @property
    def resend_configured(self) -> bool:
        return bool(self.RESEND_API_KEY and self.RESEND_FROM_EMAIL)

    @property
    def max_image_size_bytes(self) -> int:
        return self.MAX_IMAGE_SIZE_MB * 1024 * 1024

    @property
    def max_video_size_bytes(self) -> int:
        return self.MAX_VIDEO_SIZE_MB * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
