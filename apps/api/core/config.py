from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ENVIRONMENT: str = "production"  # safe default; set "development" locally
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/vyaparsarthii"
    SECRET_KEY: str
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    ACCESS_TOKEN_MINUTES: int = 30
    REFRESH_TOKEN_DAYS: int = 30
    OTP_TTL_SECONDS: int = 300
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_SECONDS: int = 30
    # Returns the OTP in the send-otp response. Local development only.
    OTP_DEBUG: bool = False

    @model_validator(mode="after")
    def _safe(self):
        if self.ENVIRONMENT != "development":
            if self.OTP_DEBUG:
                raise ValueError("OTP_DEBUG is only allowed when ENVIRONMENT=development")
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith("change-me"):
                raise ValueError("SECRET_KEY must be a random value of at least 32 characters")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
