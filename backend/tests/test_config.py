"""
DocFlow AI - Configuration Tests
Sprint 1 - Backend

Tests application settings, environment variables,
production requirements, CORS, secrets, file limits,
AI configuration, and settings caching.

No database connection or external service is required.
"""

import pytest

from pydantic import SecretStr, ValidationError

from app.core.config import Settings, get_settings


# ============================================================
# 1. TEST CONSTANTS
# ============================================================

TEST_DATABASE_URL = (
    "postgresql+psycopg://"
    "test_user:test_password@localhost:5432/test_db"
)

TEST_JWT_SECRET = (
    "docflow-ai-test-configuration-"
    "secret-key-2026-only"
)


# ============================================================
# 2. TEST SETTINGS FACTORY
# ============================================================

def build_test_settings(**overrides) -> Settings:
    """
    Build isolated settings without loading the
    project's .env file.
    """

    values = {
        "APP_ENV": "development",
        "DATABASE_URL": None,
        "JWT_SECRET": None,
    }

    values.update(overrides)

    return Settings(
        _env_file=None,
        **values,
    )


# ============================================================
# 3. DEFAULT CONFIGURATION
# ============================================================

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


# ============================================================
# 4. CUSTOM CONFIGURATION
# ============================================================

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


# ============================================================
# 5. DEVELOPMENT ENVIRONMENT
# ============================================================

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


# ============================================================
# 6. PRODUCTION ENVIRONMENT
# ============================================================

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


# ============================================================
# 7. DATABASE CONFIGURATION
# ============================================================

def test_database_url_can_be_configured() -> None:
    settings = build_test_settings(
        DATABASE_URL=TEST_DATABASE_URL,
    )

    assert settings.DATABASE_URL == TEST_DATABASE_URL


def test_settings_do_not_connect_to_database() -> None:
    """
    Constructing Settings only stores configuration.
    It does not require a running PostgreSQL server.
    """

    settings = build_test_settings(
        DATABASE_URL=TEST_DATABASE_URL,
    )

    assert isinstance(settings.DATABASE_URL, str)


# ============================================================
# 8. JWT SECRET PROTECTION
# ============================================================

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


# ============================================================
# 9. CORS CONFIGURATION
# ============================================================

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


# ============================================================
# 10. AI PROCESSING CONFIGURATION
# ============================================================

def test_default_ai_processing_mode() -> None:
    settings = build_test_settings()

    assert settings.AI_PROCESSING_MODE == "fake"


def test_ai_processing_mode_accepts_fake() -> None:
    """
    Sprint 1 uses fake AI processing.
    """

    settings = build_test_settings(
        AI_PROCESSING_MODE="fake",
    )

    assert settings.AI_PROCESSING_MODE == "fake"


def test_ai_processing_mode_accepts_real() -> None:
    """
    Real mode is reserved for future integration.
    """

    settings = build_test_settings(
        AI_PROCESSING_MODE="real",
    )

    assert settings.AI_PROCESSING_MODE == "real"


def test_ai_processing_mode_rejects_unknown_value() -> None:
    """
    The current config accepts 'fake' or 'real'.
    """

    with pytest.raises(ValidationError):
        build_test_settings(
            AI_PROCESSING_MODE="mock",
        )


# ============================================================
# 11. ENVIRONMENT VARIABLES
# ============================================================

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


# ============================================================
# 12. SETTINGS CACHE
# ============================================================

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

        assert settings.APP_NAME == (
            "DocFlow AI Cache Test"
        )

    finally:
        get_settings.cache_clear()


# ============================================================
# END OF CONFIGURATION TESTS
# ============================================================