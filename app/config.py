import logging
import os
from pathlib import Path
from urllib.parse import urlsplit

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

        self.GEMINI_API_KEY = self._get_optional("GEMINI_API_KEY")
        self.GROQ_API_KEY = self._get_optional("GROQ_API_KEY")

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

        self.DATA_DIR = Path(
            os.getenv("DATA_DIR", str(BASE_DIR))
        ).resolve()

        self.validate()

        self.DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

    @staticmethod
    def _get_optional(name: str):
        value = os.getenv(name)
        return value.strip() if value and value.strip() else None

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

    def validate(self):

        if self.APP_ENV not in self.ALLOWED_ENVIRONMENTS:
            raise ValueError(
                "APP_ENV must be development, testing, or production."
            )

        if self.LOG_LEVEL not in logging._nameToLevel:
            raise ValueError("Invalid LOG_LEVEL.")

        if not self.APP_NAME:
            raise ValueError("APP_NAME cannot be empty.")

        if not self.GEMINI_MODEL:
            raise ValueError("GEMINI_MODEL cannot be empty.")

        if not self.GROQ_MODEL:
            raise ValueError("GROQ_MODEL cannot be empty.")


settings = Settings()
