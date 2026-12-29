from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    # Application configuration

    APP_NAME: str = "Employment Marketplace API"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"

    # Phase 2.9: single-instance development admission controls.
    HARDEN_RATE_ENABLED: bool = True
    RATE_GENERAL: int = Field(default=120, ge=1, le=100000)
    RATE_LOGIN: int = Field(default=10, ge=1, le=100000)
    RATE_REGISTER: int = Field(default=5, ge=1, le=100000)
    RATE_ACCOUNT_CODE: int = Field(default=5, ge=1, le=100000)
    RATE_REFRESH: int = Field(default=30, ge=1, le=100000)
    RATE_SEARCH: int = Field(default=30, ge=1, le=100000)
    RATE_VOICE: int = Field(default=5, ge=1, le=100000)
    RATE_CLASSIFY: int = Field(default=20, ge=1, le=100000)
    HTTP_MAX_BODY_BYTES: int = Field(default=1048576, ge=1024, le=10485760)
    HTTP_BODY_TIMEOUT: float = Field(default=30, gt=0, le=120)
    HTTP_MAX_INFLIGHT: int = Field(default=32, ge=1, le=128)
    AI_MAX_INFLIGHT: int = Field(default=2, ge=1, le=8)
    # Further AI requests wait in line this long before they are told to retry.
    AI_MAX_WAITING: int = Field(default=16, ge=0, le=64)
    AI_WAIT_SECONDS: float = Field(default=30, gt=0, le=60)
    HARDEN_HSTS: bool = False
    # Count limits per visitor behind a Cloudflare tunnel. Only safe while the
    # backend listens on 127.0.0.1, so that only this computer can reach it.
    TRUST_CF_CONNECTING_IP: bool = False
    CORS_ORIGINS: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:3000", "http://127.0.0.1:3000"]
    TRUSTED_HOSTS: list[str] = ["localhost", "127.0.0.1", "testserver"]

    # Profile photos are private files, kept outside the database and Git.
    PROFILE_PHOTO_DIR: Path = BASE_DIR / "uploads" / "profile_photos"

    # Database configuration

    DB_HOST: str = "127.0.0.1"
    DB_PORT: int = 3306
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: str = Field(repr=False)

    # JWT configuration

    JWT_SECRET_KEY: str = Field(
        min_length=64,
        repr=False,
    )

    JWT_ALGORITHM: Literal["HS256"] = "HS256"

    JWT_ISSUER: str = "employment-marketplace"

    JWT_AUDIENCE: str = "employment-marketplace-api"

    # Token expiration configuration

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=15,
        gt=0,
    )

    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(
        default=7,
        gt=0,
    )

    # Password configuration

    PASSWORD_MIN_LENGTH: int = Field(
        default=8,
        ge=8,
    )

    PASSWORD_MAX_LENGTH: int = Field(
        default=128,
        ge=8,
        le=1024,
    )

    # Outgoing email, off until both values are set (app.scripts.setup_email).
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = Field(default="", repr=False)

    # Environment configuration

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # Authentication settings validation

    @model_validator(mode="after")
    def validate_password_limits(self) -> "Settings":

        if self.PASSWORD_MIN_LENGTH > self.PASSWORD_MAX_LENGTH:
            raise ValueError(
                "PASSWORD_MIN_LENGTH cannot exceed "
                "PASSWORD_MAX_LENGTH"
            )

        if "*" in self.CORS_ORIGINS or "*" in self.TRUSTED_HOSTS:
            raise ValueError("Explicit CORS origins and trusted hosts required")
        if self.APP_ENV.lower() == "production":
            if not self.HARDEN_RATE_ENABLED or not self.HARDEN_HSTS:
                raise ValueError("Production requires rate limiting and HSTS")
            if "testserver" in self.TRUSTED_HOSTS:
                raise ValueError("Set production trusted hosts explicitly")
        return self

    # Whether the site can send email

    @property
    def email_enabled(self) -> bool:

        return bool(self.SMTP_USERNAME and self.SMTP_PASSWORD)

    # Database connection URL

    @property
    def database_url(self) -> URL:

        return URL.create(
            drivername="mysql+pymysql",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
            query={"charset": "utf8mb4"},
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
