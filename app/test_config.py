import pytest

from app.config import Settings


def configure_valid_environment(monkeypatch, tmp_path):

    values = {
        "APP_ENV": "testing",
        "APP_NAME": "Test Orchestrator",
        "LOG_LEVEL": "INFO",
        "GEMINI_MODEL": "test-gemini-model",
        "GROQ_MODEL": "test-groq-model",
        "DATA_DIR": str(tmp_path),
        "CORS_ORIGINS": (
            "http://localhost:5173,"
            "http://127.0.0.1:5173"
        ),
    }

    for key, value in values.items():
        monkeypatch.setenv(key, value)

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


def test_settings_accept_valid_configuration(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)

    settings = Settings()

    assert settings.APP_ENV == "testing"
    assert settings.APP_NAME == "Test Orchestrator"
    assert settings.LOG_LEVEL == "INFO"
    assert settings.CORS_ORIGINS == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_settings_allow_missing_optional_api_keys(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)

    settings = Settings()

    assert settings.GEMINI_API_KEY is None
    assert settings.GROQ_API_KEY is None


def test_settings_reject_invalid_app_environment(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("APP_ENV", "staging")

    with pytest.raises(ValueError, match="APP_ENV"):
        Settings()


def test_settings_reject_invalid_log_level(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("LOG_LEVEL", "INVALID")

    with pytest.raises(ValueError, match="LOG_LEVEL"):
        Settings()


def test_settings_reject_empty_app_name(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("APP_NAME", "   ")

    with pytest.raises(ValueError, match="APP_NAME"):
        Settings()


def test_settings_reject_empty_model_name(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("GEMINI_MODEL", "   ")

    with pytest.raises(ValueError, match="GEMINI_MODEL"):
        Settings()


@pytest.mark.parametrize(
    "origin",
    [
        "ftp://example.com",
        "https://example.com/api",
        "https://user:password@example.com",
        "https://example.com?token=value",
        "*",
    ],
)
def test_settings_reject_invalid_cors_origins(
    monkeypatch,
    tmp_path,
    origin
):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CORS_ORIGINS", origin)

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings()


def test_settings_reject_empty_cors_origins(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CORS_ORIGINS", " , ")

    with pytest.raises(ValueError, match="CORS_ORIGINS"):
        Settings()


@pytest.mark.parametrize(
    "origins",
    [
        "https://example.com,https://EXAMPLE.com",
        "https://example.com,https://example.com:443",
        "http://example.com,http://example.com:80",
    ],
)
def test_settings_reject_duplicate_normalized_cors_origins(
    monkeypatch,
    tmp_path,
    origins,
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("CORS_ORIGINS", origins)

    with pytest.raises(ValueError, match="duplicate"):
        Settings()

def test_settings_accept_configured_production_origin(
    monkeypatch,
    tmp_path
):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://frontend.example.com"
    )

    settings = Settings()

    assert settings.CORS_ORIGINS == [
        "https://frontend.example.com"
    ]
