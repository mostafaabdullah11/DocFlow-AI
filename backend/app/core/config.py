
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

from pydantic import (
    AliasChoices,
    Field,
    SecretStr,
    model_validator,
)

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


PROJECT_ROOT = Path(__file__).resolve().parents[3]

ENV_FILE = PROJECT_ROOT / ".env"


class Settings(BaseSettings):

    # Application settings

    APP_NAME: str = "DocFlow AI"

    APP_VERSION: str = "0.1.0"

    APP_ENV: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    DEBUG: bool = False

    # Database settings

    DATABASE_URL: str | None = None

    AUTH_STORAGE: Literal[
        "memory",
        "postgres",
    ] = "memory"

    DB_POOL_SIZE: int = Field(
        default=5,
        ge=1,
        le=100,
    )

    DB_MAX_OVERFLOW: int = Field(
        default=10,
        ge=0,
        le=100,
    )

    DB_POOL_TIMEOUT: int = Field(
        default=5,
        ge=1,
        le=120,
    )

    DB_POOL_RECYCLE: int = Field(
        default=1800,
        ge=60,
        le=86400,
    )

    DB_CONNECT_TIMEOUT: int = Field(
        default=5,
        ge=1,
        le=60,
    )

    # JWT settings

    JWT_SECRET: SecretStr | None = None

    JWT_ALGORITHM: str = "HS256"

    JWT_EXPIRATION_HOURS: int = Field(
        default=8,
        ge=1,
        le=168,
    )

    ACCESS_TOKEN_MINUTES: int = Field(
        default=15,
        ge=1,
        le=15,
    )

    MFA_ENCRYPTION_KEY: SecretStr | None = None

    SESSION_IDLE_MINUTES: int = Field(
        default=30,
        ge=1,
        le=30,
    )

    SESSION_ABSOLUTE_HOURS: int = Field(
        default=8,
        ge=1,
        le=8,
    )

    AUTH_EMAIL_VERIFICATION_REQUIRED: bool = False
    AUTH_TRUSTED_DEVICES_ENABLED: bool = False

    AUTH_EMAIL_OTP_KEY: SecretStr | None = None

    AUTH_SMTP_HOST: str = ""

    AUTH_SMTP_PORT: int = Field(
        default=465,
        ge=1,
        le=65535,
    )

    AUTH_SMTP_FROM: str = ""
    AUTH_SMTP_USERNAME: str = ""
    AUTH_SMTP_PASSWORD: SecretStr | None = None

    COOKIE_SECURE: bool | None = None

    # CORS settings

    ALLOWED_ORIGINS: str = Field(
        default=(
            "http://localhost:5173,"
            "http://127.0.0.1:5173"
        ),
        validation_alias=AliasChoices(
            "CORS_ORIGINS",
            "ALLOWED_ORIGINS",
        ),
    )

    # Upload settings

    MAX_UPLOAD_SIZE: int = Field(
        default=10 * 1024 * 1024,
        gt=0,
    )

    MAX_PDF_PAGES: int = Field(
        default=10,
        gt=0,
    )

    ALLOWED_FILE_EXTENSIONS: tuple[str, ...] = (
        ".pdf",
        ".jpg",
        ".jpeg",
        ".png",
        ".xlsx",
    )

    ALLOWED_DOCUMENT_TYPES: tuple[str, ...] = (
        "INVOICE",
        "PO",
    )

    # AI settings

    AI_PROCESSING_MODE: Literal[
        "fake",
        "real",
    ] = "fake"

    # Observability settings

    INTERNAL_METRICS_TOKEN: SecretStr | None = None

    LOG_LEVEL: Literal[
        "DEBUG",
        "INFO",
        "WARNING",
        "ERROR",
        "CRITICAL",
    ] = "INFO"

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
        hide_input_in_errors=True,
    )

    @property
    def cors_origins(self) -> list[str]:

        origins = [
            origin.strip()
            for origin in self.ALLOWED_ORIGINS.split(",")
            if origin.strip()
        ]

        return list(dict.fromkeys(origins))

    @property
    def is_development(self) -> bool:

        return self.APP_ENV == "development"

    @property
    def is_testing(self) -> bool:

        return self.APP_ENV == "testing"

    @property
    def secure_cookies(self) -> bool:

        if self.COOKIE_SECURE is None:
            return self.is_production

        return self.COOKIE_SECURE

    @property
    def is_production(self) -> bool:

        return self.APP_ENV == "production"

    @model_validator(mode="after")
    def validate_production_settings(self):

        if self.AUTH_EMAIL_VERIFICATION_REQUIRED and self.AUTH_STORAGE != "postgres":
            raise ValueError(
                "Email verification requires PostgreSQL."
            )

        if self.AUTH_TRUSTED_DEVICES_ENABLED and (
            self.AUTH_STORAGE != "postgres"
            or not self.AUTH_EMAIL_VERIFICATION_REQUIRED
            or not self.secure_cookies
        ):
            raise ValueError("Trusted devices require PostgreSQL, email verification and secure cookies.")

        if self.JWT_ALGORITHM != "HS256":

            raise ValueError(
                "Unsupported JWT algorithm."
            )

        for origin in self.cors_origins:

            parsed = urlsplit(origin)

            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.path
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):

                raise ValueError(
                    "CORS origins must be explicit HTTP(S) origins."
                )

            if self.is_production and (
                parsed.scheme != "https"
                or parsed.hostname in {
                    "localhost",
                    "127.0.0.1",
                    "::1",
                }
            ):

                raise ValueError(
                    "Production requires explicit HTTPS origins."
                )

        if self.is_production:

            if not self.secure_cookies:

                raise ValueError(
                    "Secure cookies required in production."
                )

            if self.AUTH_STORAGE != "postgres":

                raise ValueError(
                    "Production requires PostgreSQL."
                )

            if not self.DATABASE_URL:

                raise ValueError(
                    "DATABASE_URL must be configured."
                )

            if not self.DATABASE_URL.startswith(
                "postgresql+psycopg://"
            ):

                raise ValueError(
                    "DATABASE_URL must use psycopg."
                )

            if self.JWT_SECRET is None:

                raise ValueError(
                    "JWT_SECRET must be configured."
                )

            secret = self.JWT_SECRET.get_secret_value()

            if (
                len(secret.encode("utf-8")) < 32
                or not secret.strip()
                or secret == "SET_RANDOM_SECRET_LOCALLY"
            ):

                raise ValueError(
                    "A strong JWT_SECRET is required."
                )

            if self.MFA_ENCRYPTION_KEY is None:

                raise ValueError(
                    "MFA_ENCRYPTION_KEY must be configured."
                )

            try:

                Fernet(
                    self.MFA_ENCRYPTION_KEY
                    .get_secret_value()
                    .encode("ascii")
                )

            except (ValueError, UnicodeError) as exc:

                raise ValueError(
                    "Invalid MFA encryption key."
                ) from exc

            if not self.cors_origins:

                raise ValueError(
                    "At least one production CORS origin is required."
                )

            if self.DEBUG:

                raise ValueError(
                    "Debug mode is forbidden in production."
                )

        if self.is_production:
            if not self.AUTH_EMAIL_VERIFICATION_REQUIRED:
                raise ValueError("Production requires email verification.")

            key = self.AUTH_EMAIL_OTP_KEY
            password = self.AUTH_SMTP_PASSWORD
            if (
                key is None
                or len(key.get_secret_value().strip().encode()) < 32
                or key.get_secret_value() == self.JWT_SECRET.get_secret_value()
                or not self.AUTH_SMTP_HOST.strip()
                or not self.AUTH_SMTP_FROM.strip()
                or not self.AUTH_SMTP_USERNAME.strip()
                or password is None
                or not password.get_secret_value().strip()
            ):
                raise ValueError("Production requires valid SMTP and email OTP settings.")

        return self


@lru_cache
def get_settings() -> Settings:

    return Settings()
