
"""DocFlow AI configuration tests."""

import pytest

from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings


TEST_DATABASE_URL = (
    "postgresql+psycopg://"
    "test_user:test_password@localhost:5432/test_db"
)

TEST_JWT_SECRET = (
    "docflow-ai-test-configuration-"
    "secret-key-2026-only"
)


def build_test_settings(**overrides) -> Settings:
    values = {
        "APP_ENV": "development",
        "DATABASE_URL": None,
        "JWT_SECRET": None,
    }

    if overrides.get("APP_ENV") == "production":
        values.update(
            AUTH_STORAGE="postgres",
            AUTH_EMAIL_VERIFICATION_REQUIRED=True,
            AUTH_EMAIL_OTP_KEY="test-email-otp-key-for-configuration-only-123",
            AUTH_SMTP_HOST="smtp.example.test",
            AUTH_SMTP_FROM="verification@example.test",
            AUTH_SMTP_USERNAME="test-user",
            AUTH_SMTP_PASSWORD="synthetic-test-password",
            ALLOWED_ORIGINS="https://docflow.example.test",
            MFA_ENCRYPTION_KEY=Fernet.generate_key().decode("ascii"),
            AI_PROCESSING_MODE="real",
            DEBUG=False,
        )

    values.update(overrides)

    return Settings(
        _env_file=None,
        **values,
    )


def test_default_app_name() -> None:
    settings = build_test_settings()
    assert isinstance(settings.APP_NAME, str)
    assert settings.APP_NAME.strip()


def test_default_app_version() -> None:
    settings = build_test_settings()
    assert isinstance(settings.APP_VERSION, str)
    assert settings.APP_VERSION.strip()


def test_debug_is_boolean() -> None:
    settings = build_test_settings()
    assert isinstance(settings.DEBUG, bool)


def test_default_jwt_algorithm() -> None:
    settings = build_test_settings()
    assert settings.JWT_ALGORITHM == "HS256"


def test_jwt_expiration_is_positive() -> None:
    settings = build_test_settings()
    assert settings.JWT_EXPIRATION_HOURS > 0


def test_file_limits_are_positive() -> None:
    settings = build_test_settings()
    assert settings.MAX_UPLOAD_SIZE > 0
    assert settings.MAX_PDF_PAGES > 0


def test_custom_app_name() -> None:
    settings = build_test_settings(
        APP_NAME="DocFlow AI Testing",
    )
    assert settings.APP_NAME == "DocFlow AI Testing"


def test_custom_app_version() -> None:
    settings = build_test_settings(
        APP_VERSION="2.5.0",
    )
    assert settings.APP_VERSION == "2.5.0"


def test_custom_jwt_expiration() -> None:
    settings = build_test_settings(
        JWT_EXPIRATION_HOURS=12,
    )
    assert settings.JWT_EXPIRATION_HOURS == 12


def test_custom_logging_level() -> None:
    settings = build_test_settings(
        LOG_LEVEL="WARNING",
    )
    assert settings.LOG_LEVEL == "WARNING"


def test_custom_upload_limit() -> None:
    ten_megabytes = 10 * 1024 * 1024

    settings = build_test_settings(
        MAX_UPLOAD_SIZE=ten_megabytes,
    )

    assert settings.MAX_UPLOAD_SIZE == ten_megabytes


def test_custom_pdf_page_limit() -> None:
    settings = build_test_settings(
        MAX_PDF_PAGES=75,
    )
    assert settings.MAX_PDF_PAGES == 75


def test_development_is_not_production() -> None:
    settings = build_test_settings(
        APP_ENV="development",
    )
    assert settings.is_development is True
    assert settings.is_production is False


def test_development_allows_missing_database() -> None:
    settings = build_test_settings(
        DATABASE_URL=None,
    )
    assert settings.DATABASE_URL is None


def test_development_allows_missing_jwt_secret() -> None:
    settings = build_test_settings(
        JWT_SECRET=None,
    )
    assert settings.JWT_SECRET is None


def test_development_debug_can_be_enabled() -> None:
    settings = build_test_settings(
        DEBUG=True,
    )
    assert settings.DEBUG is True


def test_testing_environment_is_detected() -> None:
    settings = build_test_settings(
        APP_ENV="testing",
    )
    assert settings.is_testing is True
    assert settings.is_production is False


def test_production_environment_is_detected() -> None:
    settings = build_test_settings(
        APP_ENV="production",
        DATABASE_URL=TEST_DATABASE_URL,
        JWT_SECRET=TEST_JWT_SECRET,
    )
    assert settings.is_production is True


def test_production_requires_database_url() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(
            APP_ENV="production",
            DATABASE_URL=None,
            JWT_SECRET=TEST_JWT_SECRET,
        )


def test_production_requires_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(
            APP_ENV="production",
            DATABASE_URL=TEST_DATABASE_URL,
            JWT_SECRET=None,
        )


def test_production_rejects_empty_secret() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(
            APP_ENV="production",
            DATABASE_URL=TEST_DATABASE_URL,
            JWT_SECRET="",
        )


def test_production_accepts_required_settings() -> None:
    settings = build_test_settings(
        APP_ENV="production",
        DATABASE_URL=TEST_DATABASE_URL,
        JWT_SECRET=TEST_JWT_SECRET,
        DEBUG=False,
    )
    assert settings.is_production is True
    assert settings.DATABASE_URL == TEST_DATABASE_URL
    assert settings.DEBUG is False


def test_database_url_can_be_configured() -> None:
    settings = build_test_settings(
        DATABASE_URL=TEST_DATABASE_URL,
    )
    assert settings.DATABASE_URL == TEST_DATABASE_URL


def test_settings_do_not_connect_to_database() -> None:
    settings = build_test_settings(
        DATABASE_URL=TEST_DATABASE_URL,
    )
    assert isinstance(settings.DATABASE_URL, str)


def test_jwt_secret_uses_secretstr() -> None:
    settings = build_test_settings(
        JWT_SECRET=TEST_JWT_SECRET,
    )
    assert isinstance(settings.JWT_SECRET, SecretStr)


def test_jwt_secret_can_be_retrieved() -> None:
    settings = build_test_settings(
        JWT_SECRET=TEST_JWT_SECRET,
    )
    assert settings.JWT_SECRET is not None
    assert (
        settings.JWT_SECRET.get_secret_value()
        == TEST_JWT_SECRET
    )


def test_jwt_secret_is_hidden_from_repr() -> None:
    settings = build_test_settings(
        JWT_SECRET=TEST_JWT_SECRET,
    )
    assert TEST_JWT_SECRET not in repr(settings)


def test_single_cors_origin() -> None:
    settings = build_test_settings(
        ALLOWED_ORIGINS="http://localhost:5173",
    )
    assert settings.cors_origins == [
        "http://localhost:5173",
    ]


def test_multiple_cors_origins() -> None:
    settings = build_test_settings(
        ALLOWED_ORIGINS=(
            "http://localhost:3000,"
            "http://localhost:5173"
        ),
    )
    assert settings.cors_origins == [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


def test_cors_removes_whitespace() -> None:
    settings = build_test_settings(
        ALLOWED_ORIGINS=(
            " http://localhost:3000 , "
            "http://localhost:5173 "
        ),
    )
    assert settings.cors_origins == [
        "http://localhost:3000",
        "http://localhost:5173",
    ]


def test_empty_cors_origins() -> None:
    settings = build_test_settings(
        ALLOWED_ORIGINS="",
    )
    assert settings.cors_origins == []


def test_default_ai_processing_mode() -> None:
    settings = build_test_settings()
    assert settings.AI_PROCESSING_MODE == "fake"


def test_ai_processing_mode_accepts_fake() -> None:
    settings = build_test_settings(
        AI_PROCESSING_MODE="fake",
    )
    assert settings.AI_PROCESSING_MODE == "fake"


def test_ai_processing_mode_accepts_real() -> None:
    settings = build_test_settings(
        AI_PROCESSING_MODE="real",
    )
    assert settings.AI_PROCESSING_MODE == "real"


def test_ai_processing_mode_rejects_unknown_value() -> None:
    with pytest.raises(ValidationError):
        build_test_settings(
            AI_PROCESSING_MODE="mock",
        )


def test_app_name_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "APP_NAME",
        "DocFlow AI Environment Test",
    )

    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL=None,
        JWT_SECRET=None,
    )

    assert settings.APP_NAME == (
        "DocFlow AI Environment Test"
    )


def test_debug_environment_string(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DEBUG", "true")

    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL=None,
        JWT_SECRET=None,
    )

    assert settings.DEBUG is True


def test_explicit_setting_overrides_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "APP_NAME",
        "Environment Application",
    )

    settings = build_test_settings(
        APP_NAME="Explicit Application",
    )

    assert settings.APP_NAME == "Explicit Application"


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()

    try:
        first = get_settings()
        second = get_settings()

        assert first is second

    finally:
        get_settings.cache_clear()


def test_get_settings_reads_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "APP_NAME",
        "DocFlow AI Cache Test",
    )
    monkeypatch.setenv(
        "APP_ENV",
        "development",
    )

    get_settings.cache_clear()

    try:
        settings = get_settings()

        assert settings.APP_NAME == "DocFlow AI Cache Test"

    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize("overrides", [
    {"AUTH_EMAIL_VERIFICATION_REQUIRED": False},
    {"AUTH_EMAIL_OTP_KEY": None},
    {"AUTH_EMAIL_OTP_KEY": " " * 40},
    {"AUTH_EMAIL_OTP_KEY": TEST_JWT_SECRET},
    {"AUTH_SMTP_HOST": " "},
    {"AUTH_SMTP_FROM": ""},
    {"AUTH_SMTP_USERNAME": ""},
    {"AUTH_SMTP_PASSWORD": None},
    {"AUTH_SMTP_PASSWORD": " "},
])
def test_production_rejects_incomplete_email_security(overrides):
    with pytest.raises(ValidationError, match="Production requires"):
        build_test_settings(
            APP_ENV="production",
            DATABASE_URL=TEST_DATABASE_URL,
            JWT_SECRET=TEST_JWT_SECRET,
            **overrides,
        )
