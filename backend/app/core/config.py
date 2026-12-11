# ==========================================
# DOCFLOW AI - CONFIGURATION MANAGEMENT
# ==========================================

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# ==========================================
# PROJECT PATHS
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parents[3]

ENV_FILE = PROJECT_ROOT / ".env"


# ==========================================
# APPLICATION SETTINGS
# ==========================================

class Settings(BaseSettings):

    # --------------------------------------
    # GENERAL APPLICATION SETTINGS
    # --------------------------------------

    APP_NAME: str = "DocFlow AI"

    APP_VERSION: str = "0.1.0"

    APP_ENV: Literal[
        "development",
        "testing",
        "production"
    ] = "development"

    DEBUG: bool = False


    # --------------------------------------
    # DATABASE CONFIGURATION
    # --------------------------------------

    DATABASE_URL: str | None = None

    AUTH_STORAGE: Literal[
        "memory",
        "postgres"
    ] = "memory"


    # --------------------------------------
    # JWT AUTHENTICATION
    # --------------------------------------

    JWT_SECRET: SecretStr | None = None

    JWT_ALGORITHM: str = "HS256"

    JWT_EXPIRATION_HOURS: int = Field(
        default=8,
        ge=1,
        le=168
    )


    # --------------------------------------
    # CORS CONFIGURATION
    # --------------------------------------

    ALLOWED_ORIGINS: str = (
        "http://localhost:5173,"
        "http://127.0.0.1:5173"
    )


    # --------------------------------------
    # DOCUMENT UPLOAD CONFIGURATION
    # --------------------------------------

    MAX_UPLOAD_SIZE: int = Field(
        default=10 * 1024 * 1024,
        gt=0
    )

    MAX_PDF_PAGES: int = Field(
        default=10,
        gt=0
    )

    ALLOWED_FILE_EXTENSIONS: tuple[str, ...] = (
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png"
    )

    ALLOWED_DOCUMENT_TYPES: tuple[str, ...] = (
        "INVOICE",
        "PO"
    )


    # --------------------------------------
    # AI PROCESSING CONFIGURATION
    # --------------------------------------

    AI_PROCESSING_MODE: Literal[
        "fake",
        "real"
    ] = "fake"


    # --------------------------------------
    # LOGGING CONFIGURATION
    # --------------------------------------

    INTERNAL_METRICS_TOKEN: SecretStr | None = None

    LOG_LEVEL: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL"
    ] = "INFO"


    # --------------------------------------
    # PYDANTIC SETTINGS
    # --------------------------------------

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


    # --------------------------------------
    # CORS ORIGINS
    # --------------------------------------

    @property
    def cors_origins(self) -> list[str]:

        return [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]


    # --------------------------------------
    # ENVIRONMENT HELPERS
    # --------------------------------------

    @property
    def is_development(self) -> bool:

        return self.APP_ENV == "development"


    @property
    def is_testing(self) -> bool:

        return self.APP_ENV == "testing"


    @property
    def is_production(self) -> bool:

        return self.APP_ENV == "production"


    # --------------------------------------
    # PRODUCTION VALIDATION
    # --------------------------------------

    @model_validator(mode="after")
    def validate_production_settings(self):

        for origin in self.cors_origins:
            parsed = urlsplit(origin)
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                    or parsed.username or parsed.password or parsed.path
                    or parsed.query or parsed.fragment or "*" in origin):
                raise ValueError("CORS origins must be explicit HTTP(S) origins.")

        if self.APP_ENV == "production":

            if self.DATABASE_URL is None:
                raise ValueError(
                    "DATABASE_URL must be configured in production."
                )

            if self.JWT_SECRET is None:
                raise ValueError(
                    "JWT_SECRET must be configured in production."
                )

            if not self.JWT_SECRET.get_secret_value().strip():
                raise ValueError(
                    "JWT_SECRET cannot be empty in production."
                )

        return self


# ==========================================
# SETTINGS INSTANCE
# ==========================================

@lru_cache
def get_settings() -> Settings:

    """
    Return a cached application settings instance.

    Settings are loaded from environment variables
    and the project's .env file.

    The cache prevents repeated configuration loading.
    """

    return Settings()
