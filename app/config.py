
import os
import logging
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)


class Settings:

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

        self.DATA_DIR = Path(
            os.getenv("DATA_DIR", str(BASE_DIR))
        ).resolve()

        self.DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        self.validate()

    @staticmethod
    def _get_optional(name: str):
        value = os.getenv(name)
        return value.strip() if value else None

    def validate(self):

        if self.LOG_LEVEL not in logging._nameToLevel:
            raise ValueError(
                f"Invalid LOG_LEVEL: {self.LOG_LEVEL}"
            )

        if not self.APP_NAME:
            raise ValueError("APP_NAME cannot be empty.")

        if not self.GEMINI_MODEL:
            raise ValueError("GEMINI_MODEL cannot be empty.")

        if not self.GROQ_MODEL:
            raise ValueError("GROQ_MODEL cannot be empty.")


settings = Settings()
