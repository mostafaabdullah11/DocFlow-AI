# ==========================================
# DOCFLOW AI - CONFIGURATION MANAGEMENT
# ==========================================

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# ==========================================
# PROJECT PATHS
# ==========================================

# Absolute path to the DocFlow-AI project root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]

# Environment configuration file.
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


    # --------------------------------------
    # JWT AUTHENTICATION CONFIGURATION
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

    # Maximum allowed file size: 10 MB.
    MAX_UPLOAD_SIZE: int = Field(
        default=10 * 1024 * 1024,
        gt=0
    )

    # Maximum number of pages in a PDF.
    MAX_PDF_PAGES: int = Field(
        default=10,
        gt=0
    )

    # Supported document formats.
    ALLOWED_FILE_EXTENSIONS: tuple[str, ...] = (
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png"
    )

    # Supported business document types.
    ALLOWED_DOCUMENT_TYPES: tuple[str, ...] = (
        "INVOICE",
        "PO"
    )


    # --------------------------------------
    # AI PROCESSING CONFIGURATION
    # --------------------------------------

    # During Sprint 1, fake AI is used.
    # Real processing will be integrated later.

    AI_PROCESSING_MODE: Literal[
        "fake",
        "real"
    ] = "fake"


    # --------------------------------------
    # LOGGING CONFIGURATION
    # --------------------------------------

    LOG_LEVEL: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL"
    ] = "INFO"


    # --------------------------------------
    # PYDANTIC SETTINGS CONFIGURATION
    # --------------------------------------

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )


    # --------------------------------------
    # CORS ORIGINS PARSER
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
    # PRODUCTION CONFIGURATION VALIDATION
    # --------------------------------------

    @model_validator(mode="after")
    def validate_production_settings(self):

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