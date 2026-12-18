import pytest

from app.config import Settings


def configure_valid_environment(monkeypatch, tmp_path):

    values = {
        "APP_ENV": "testing",
        "APP_NAME": "Test Orchestrator",
        "LOG_LEVEL": "INFO",
        "NVIDIA_MODEL": "test-nvidia-model",
        "GEMINI_MODEL": "test-gemini-model",
        "GROQ_MODEL": "test-groq-model",
        "CORS_ORIGINS": (
            "http://localhost:5173,"
            "http://127.0.0.1:5173"
        ),
    }

    for key, value in values.items():
        monkeypatch.setenv(key, value)

    database_variables = (
        "DATABASE_URL", "CHECKPOINT_DATABASE_URL",
        "CHECKPOINT_MIGRATION_DATABASE_URL", "READONLY_DATABASE_URL",
        "ORCHESTRAI_APP_DB_HOST", "ORCHESTRAI_APP_DB_PORT",
        "ORCHESTRAI_APP_DB_NAME", "ORCHESTRAI_APP_DB_USER",
        "ORCHESTRAI_APP_DB_PASSWORD",
        "ORCHESTRAI_CHECKPOINT_DB_HOST", "ORCHESTRAI_CHECKPOINT_DB_PORT",
        "ORCHESTRAI_CHECKPOINT_DB_NAME", "ORCHESTRAI_CHECKPOINT_DB_USER",
        "ORCHESTRAI_CHECKPOINT_DB_PASSWORD",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_HOST",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_PORT",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_NAME",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_USER",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_PASSWORD",
        "ORCHESTRAI_READONLY_DB_HOST", "ORCHESTRAI_READONLY_DB_PORT",
        "ORCHESTRAI_READONLY_DB_NAME", "ORCHESTRAI_READONLY_DB_USER",
        "ORCHESTRAI_READONLY_DB_PASSWORD",
    )
    for variable in database_variables:
        monkeypatch.delenv(variable, raising=False)

    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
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

    assert settings.NVIDIA_API_KEY is None
    assert settings.GEMINI_API_KEY is None
    assert settings.GROQ_API_KEY is None


def test_settings_allow_missing_readonly_database_url(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.delenv("READONLY_DATABASE_URL", raising=False)

    settings = Settings()

    assert settings.READONLY_DATABASE_URL is None


def test_settings_accept_valid_readonly_database_url(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        "READONLY_DATABASE_URL",
        "postgresql+psycopg://readonly:test-password@postgres:5432/orchestrai_business"
    )

    settings = Settings()

    assert settings.READONLY_DATABASE_URL is not None
    assert settings.READONLY_DATABASE_URL.startswith(
        "postgresql+psycopg://"
    )


def test_settings_reject_invalid_readonly_database_url(monkeypatch, tmp_path):

    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        "READONLY_DATABASE_URL",
        "mysql://invalid"
    )

    with pytest.raises(ValueError, match="READONLY_DATABASE_URL"):
        Settings()


def test_settings_allow_missing_checkpoint_migration_database_url(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    settings = Settings()
    assert settings.CHECKPOINT_MIGRATION_DATABASE_URL is None


def test_settings_accept_checkpoint_migration_database_url(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        "CHECKPOINT_MIGRATION_DATABASE_URL",
        "postgresql+psycopg://migrator:password@localhost:5432/"
        "orchestrai_checkpoints",
    )
    settings = Settings()
    assert settings.get_checkpoint_migration_connection_string() == (
        "postgresql://migrator:password@localhost:5432/"
        "orchestrai_checkpoints"
    )


def test_settings_build_checkpoint_migration_url_from_components(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    values = {
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_HOST": "localhost",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_PORT": "5432",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_NAME": "orchestrai_checkpoints",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_USER": "migrator",
        "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_PASSWORD": "password",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = Settings()
    assert settings.CHECKPOINT_MIGRATION_DATABASE_URL.endswith(
        "@localhost:5432/orchestrai_checkpoints"
    )


def test_settings_reject_invalid_checkpoint_migration_database_url(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        "CHECKPOINT_MIGRATION_DATABASE_URL", "mysql://invalid"
    )
    with pytest.raises(
        ValueError, match="CHECKPOINT_MIGRATION_DATABASE_URL"
    ):
        Settings()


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



def test_settings_reject_empty_nvidia_model(monkeypatch, tmp_path):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("NVIDIA_MODEL", "   ")

    with pytest.raises(ValueError, match="NVIDIA_MODEL"):
        Settings()


def test_settings_reject_invalid_nvidia_reasoning_effort(monkeypatch, tmp_path):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("NVIDIA_REASONING_EFFORT", "maximum")

    with pytest.raises(ValueError, match="NVIDIA_REASONING_EFFORT"):
        Settings()


@pytest.mark.parametrize(
    ("url_variable", "component_variable"),
    [
        ("DATABASE_URL", "ORCHESTRAI_APP_DB_HOST"),
        ("CHECKPOINT_DATABASE_URL", "ORCHESTRAI_CHECKPOINT_DB_HOST"),
        (
            "CHECKPOINT_MIGRATION_DATABASE_URL",
            "ORCHESTRAI_CHECKPOINT_MIGRATION_DB_HOST",
        ),
        ("READONLY_DATABASE_URL", "ORCHESTRAI_READONLY_DB_HOST"),
    ],
)
def test_settings_reject_conflicting_database_configuration(
    monkeypatch, tmp_path, url_variable, component_variable
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        url_variable,
        "postgresql+psycopg://user:password@localhost:5432/business",
    )
    monkeypatch.setenv(component_variable, "localhost")

    with pytest.raises(ValueError, match="not both"):
        Settings()


def test_settings_build_database_url_with_encoded_credentials(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)

    values = {
        "ORCHESTRAI_APP_DB_HOST": "localhost",
        "ORCHESTRAI_APP_DB_PORT": "5432",
        "ORCHESTRAI_APP_DB_NAME": "business db",
        "ORCHESTRAI_APP_DB_USER": "app@user",
        "ORCHESTRAI_APP_DB_PASSWORD": "p@ss:/?#",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)

    settings = Settings()

    assert settings.DATABASE_URL == (
        "postgresql+psycopg://app%40user:p%40ss%3A%2F%3F%23"
        "@localhost:5432/business%20db"
    )


def test_settings_reject_incomplete_database_components(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("ORCHESTRAI_APP_DB_HOST", "localhost")

    with pytest.raises(ValueError, match="Incomplete PostgreSQL configuration"):
        Settings()


@pytest.mark.parametrize(
    "invalid_host",
    [
        "local host",
        "localhost/path",
        "user@localhost",
        "localhost?option=value",
        "localhost#fragment",
        "localhost\\\\path",
        ".localhost",
        "localhost.",
    ],
)
def test_settings_reject_invalid_database_hosts(
    monkeypatch, tmp_path, invalid_host
):
    configure_valid_environment(monkeypatch, tmp_path)

    values = {
        "ORCHESTRAI_APP_DB_HOST": invalid_host,
        "ORCHESTRAI_APP_DB_PORT": "5432",
        "ORCHESTRAI_APP_DB_NAME": "business",
        "ORCHESTRAI_APP_DB_USER": "app",
        "ORCHESTRAI_APP_DB_PASSWORD": "password",
    }

    for key, value in values.items():
        monkeypatch.setenv(key, value)

    with pytest.raises(ValueError, match="invalid hostname"):
        Settings()


def test_settings_default_database_component_port(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)

    values = {
        "ORCHESTRAI_APP_DB_HOST": "localhost",
        "ORCHESTRAI_APP_DB_NAME": "business",
        "ORCHESTRAI_APP_DB_USER": "app",
        "ORCHESTRAI_APP_DB_PASSWORD": "password",
    }

    for key, value in values.items():
        monkeypatch.setenv(key, value)

    settings = Settings()

    assert settings.DATABASE_URL.endswith("@localhost:5432/business")


@pytest.mark.parametrize(
    "database_url",
    [
        "postgresql+psycopg://user:pass word@localhost:5432/business",
        "postgresql+psycopg://user:password@local host:5432/business",
    ],
)
def test_settings_reject_whitespace_in_direct_database_url(
    monkeypatch, tmp_path, database_url
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv("DATABASE_URL", database_url)

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings()


def test_settings_accept_database_url_query_options(
    monkeypatch, tmp_path
):
    configure_valid_environment(monkeypatch, tmp_path)
    monkeypatch.setenv(
        "READONLY_DATABASE_URL",
        "postgresql+psycopg://readonly:password@localhost:5432/"
        "business?sslmode=require",
    )

    settings = Settings()

    assert "sslmode=require" in settings.READONLY_DATABASE_URL
