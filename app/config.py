import logging
import os
from pathlib import Path
from urllib.parse import quote, urlsplit

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)


class Settings:

    ALLOWED_ENVIRONMENTS = {
        "development",
        "testing",
        "production",
    }

    def __init__(self):

        self.NVIDIA_API_KEY = self._get_optional("NVIDIA_API_KEY")
        self.GEMINI_API_KEY = self._get_optional("GEMINI_API_KEY")
        self.GROQ_API_KEY = self._get_optional("GROQ_API_KEY")
        self.DATABASE_URL = self._get_database_url(
            "DATABASE_URL", "ORCHESTRAI_APP_DB"
        )
        self.CHECKPOINT_DATABASE_URL = self._get_database_url(
            "CHECKPOINT_DATABASE_URL", "ORCHESTRAI_CHECKPOINT_DB"
        )
        self.CHECKPOINT_MIGRATION_DATABASE_URL = self._get_database_url(
            "CHECKPOINT_MIGRATION_DATABASE_URL",
            "ORCHESTRAI_CHECKPOINT_MIGRATION_DB",
        )
        self.READONLY_DATABASE_URL = self._get_database_url(
            "READONLY_DATABASE_URL", "ORCHESTRAI_READONLY_DB"
        )

        self.NVIDIA_MODEL = os.getenv(
            "NVIDIA_MODEL",
            "nvidia/nemotron-3.5-super-vl-120b-a12b"
        ).strip()

        self.NVIDIA_REASONING_EFFORT = os.getenv(
            "NVIDIA_REASONING_EFFORT", "high"
        ).strip().lower()

        self.GEMINI_MODEL = os.getenv(
            "GEMINI_MODEL",
            "gemini-3.5-flash-lite"
        ).strip()

        self.GROQ_MODEL = os.getenv(
            "GROQ_MODEL",
            "openai/gpt-oss-20b"
        ).strip()

        self.APP_NAME = os.getenv(
            "APP_NAME",
            "Multi-Agent Orchestrator"
        ).strip()

        self.APP_ENV = os.getenv(
            "APP_ENV",
            "development"
        ).strip().lower()

        self.LOG_LEVEL = os.getenv(
            "LOG_LEVEL",
            "INFO"
        ).strip().upper()

        self.CORS_ORIGINS = self._get_cors_origins()


        self.validate()

    @staticmethod
    def _get_optional(name: str):
        value = os.getenv(name)
        return value.strip() if value and value.strip() else None

    @staticmethod
    def _get_database_url(url_variable: str, prefix: str):
        """Reject simultaneous direct-URL and component-based configuration."""
        direct_url = Settings._get_optional(url_variable)

        component_variables = (
            f"{prefix}_HOST",
            f"{prefix}_PORT",
            f"{prefix}_NAME",
            f"{prefix}_USER",
            f"{prefix}_PASSWORD",
        )

        components_configured = any(
            Settings._get_optional(name) is not None
            for name in component_variables
        )

        if direct_url and components_configured:
            raise ValueError(
                f"Configure either {url_variable} or the "
                f"{prefix}_* variables, not both."
            )

        if direct_url:
            return direct_url

        return Settings._build_database_url(prefix)

    @staticmethod
    def _build_database_url(prefix: str):
        """
        Construct a PostgreSQL URL from separate environment variables.

        Passwords and usernames are percent-encoded so special characters
        cannot corrupt the connection URL.
        """
        names = {
            "host": f"{prefix}_HOST",
            "port": f"{prefix}_PORT",
            "name": f"{prefix}_NAME",
            "user": f"{prefix}_USER",
            "password": f"{prefix}_PASSWORD",
        }

        values = {
            key: Settings._get_optional(variable)
            for key, variable in names.items()
        }

        if not any(values.values()):
            return None

        missing = [
            names[key]
            for key, value in values.items()
            if key != "port" and not value
        ]

        if missing:
            raise ValueError(
                f"Incomplete PostgreSQL configuration. Missing: "
                f"{', '.join(missing)}"
            )

        host = values["host"]

        if (
            any(character.isspace() for character in host)
            or any(character in host for character in "/@?#\\")
            or host.startswith(".")
            or host.endswith(".")
        ):
            raise ValueError(
                f"{prefix}_HOST contains an invalid hostname."
            )

        port = values["port"] or "5432"

        try:
            port_number = int(port)
        except ValueError as error:
            raise ValueError(
                f"{prefix}_PORT must be a valid port number."
            ) from error

        if not 1 <= port_number <= 65535:
            raise ValueError(
                f"{prefix}_PORT must be between 1 and 65535."
            )

        return (
            "postgresql+psycopg://"
            f"{quote(values['user'], safe='')}:"
            f"{quote(values['password'], safe='')}@"
            f"{host}:{port_number}/"
            f"{quote(values['name'], safe='')}"
        )

    @staticmethod
    def _get_cors_origins():

        raw_origins = os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173"
        )

        origins = [
            origin.strip().rstrip("/")
            for origin in raw_origins.split(",")
            if origin.strip()
        ]

        if not origins:
            raise ValueError("CORS_ORIGINS must contain at least one origin.")

        validated_origins = []

        for origin in origins:

            try:
                parsed = urlsplit(origin)
                hostname = parsed.hostname
                parsed.port
            except ValueError as error:
                raise ValueError(
                    "CORS_ORIGINS contains an invalid origin."
                ) from error

            if (
                parsed.scheme not in ("http", "https")
                or not hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or "*" in origin
            ):
                raise ValueError(
                    "CORS_ORIGINS entries must be valid HTTP or HTTPS origins "
                    "without paths, credentials, query strings, or wildcards."
                )

            validated_origins.append(origin)

        normalized_origins = []

        for origin in validated_origins:
            parsed = urlsplit(origin)
            default_port = 80 if parsed.scheme.lower() == "http" else 443

            normalized_origins.append(
                (
                    parsed.scheme.lower(),
                    (parsed.hostname or "").lower(),
                    parsed.port or default_port,
                )
            )

        if len(normalized_origins) != len(set(normalized_origins)):
            raise ValueError("CORS_ORIGINS contains duplicate entries.")

        return validated_origins

    def get_checkpoint_connection_string(self):
        """Return a native Psycopg URL for LangGraph checkpoints."""
        if not self.CHECKPOINT_DATABASE_URL:
            raise RuntimeError(
                "CHECKPOINT_DATABASE_URL is required for "
                "PostgreSQL checkpoint persistence."
            )

        from sqlalchemy.engine import make_url

        return (
            make_url(self.CHECKPOINT_DATABASE_URL)
            .set(drivername="postgresql")
            .render_as_string(hide_password=False)
        )

    def get_checkpoint_migration_connection_string(self):
        """Return a native Psycopg URL for checkpoint schema migrations."""
        if not self.CHECKPOINT_MIGRATION_DATABASE_URL:
            raise RuntimeError(
                "CHECKPOINT_MIGRATION_DATABASE_URL is required for "
                "checkpoint schema migrations."
            )

        from sqlalchemy.engine import make_url

        return (
            make_url(self.CHECKPOINT_MIGRATION_DATABASE_URL)
            .set(drivername="postgresql")
            .render_as_string(hide_password=False)
        )

    def validate(self):

        if self.APP_ENV not in self.ALLOWED_ENVIRONMENTS:
            raise ValueError(
                "APP_ENV must be development, testing, or production."
            )

        if self.LOG_LEVEL not in logging._nameToLevel:
            raise ValueError("Invalid LOG_LEVEL.")

        if not self.APP_NAME:
            raise ValueError("APP_NAME cannot be empty.")

        if not self.NVIDIA_MODEL:
            raise ValueError("NVIDIA_MODEL cannot be empty.")

        if self.NVIDIA_REASONING_EFFORT not in {"none", "low", "high"}:
            raise ValueError("NVIDIA_REASONING_EFFORT must be none, low, or high.")

        if not self.GEMINI_MODEL:
            raise ValueError("GEMINI_MODEL cannot be empty.")

        if not self.GROQ_MODEL:
            raise ValueError("GROQ_MODEL cannot be empty.")
        for variable_name in (
            "DATABASE_URL",
            "CHECKPOINT_DATABASE_URL",
            "CHECKPOINT_MIGRATION_DATABASE_URL",
            "READONLY_DATABASE_URL",
        ):
            database_url = getattr(self, variable_name)

            if database_url is None:
                continue

            try:
                parsed = urlsplit(database_url)
                parsed.port
            except ValueError as error:
                raise ValueError(
                    f"{variable_name} is not a valid PostgreSQL URL."
                ) from error

            if (
                any(character.isspace() for character in database_url)
                or parsed.scheme != "postgresql+psycopg"
                or not parsed.hostname
                or not parsed.path.strip("/")
                or parsed.username is None
                or parsed.password is None
                or parsed.fragment
            ):
                raise ValueError(
                    f"{variable_name} must be a valid "
                    "postgresql+psycopg URL with credentials "
                    "and a database name."
                )


settings = Settings()
