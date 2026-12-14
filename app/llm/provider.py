
import json
import logging
from contextvars import ContextVar

from app.llm.gemini_client import (
    generate_response as generate_gemini_response
)
from app.llm.groq_client import (
    generate_response as generate_groq_response
)

logger = logging.getLogger("llm_provider")

_current_provider = ContextVar(
    "current_llm_provider",
    default=None
)

_provider_usage = ContextVar(
    "llm_provider_usage",
    default=None
)


class LLMProviderError(Exception):
    """Raised when configured LLM providers cannot complete a request."""


def start_provider_tracking():
    """Initialize provider tracking for a chat request."""
    _provider_usage.set({})


def get_last_used_provider() -> str | None:
    return _current_provider.get()


def get_provider_usage() -> dict:
    usage = _provider_usage.get()
    return dict(usage) if usage is not None else {}


def record_provider(provider_name: str, agent_name: str):
    _current_provider.set(provider_name)

    usage = _provider_usage.get()

    if usage is not None:
        usage[agent_name] = provider_name


def validate_response(response: str, json_mode: bool) -> str:
    if not response or not response.strip():
        raise ValueError("LLM returned an empty response.")

    if json_mode:
        try:
            parsed = json.loads(response)
        except json.JSONDecodeError as error:
            raise ValueError(
                f"LLM returned invalid JSON: {error}"
            ) from error

        if not isinstance(parsed, dict):
            raise ValueError(
                "Expected a JSON object, not an array or scalar."
            )

    return response


def is_non_retryable_error(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)
    return status_code in (400, 401, 403, 404, 422)


async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = True,
    agent_name: str = "unknown"
) -> str:

    _current_provider.set(None)
    gemini_error_message = None

    # Primary provider: Gemini
    try:
        logger.info(
            "Agent '%s' attempting Gemini.",
            agent_name
        )

        response = await generate_gemini_response(
            prompt=prompt,
            system_instruction=system_instruction,
            json_mode=json_mode
        )

        response = validate_response(response, json_mode)

        record_provider("gemini", agent_name)

        logger.info(
            "Agent '%s' completed using Gemini.",
            agent_name
        )

        return response

    except Exception as error:
        gemini_error_message = str(error)

        logger.warning(
            "Gemini failed for agent '%s': %s",
            agent_name,
            error
        )

        if is_non_retryable_error(error):
            raise LLMProviderError(
                f"Gemini returned a non-retryable error: {error}"
            ) from error

    # Fallback provider: Groq
    try:
        logger.info(
            "Agent '%s' attempting Groq fallback.",
            agent_name
        )

        response = await generate_groq_response(
            prompt=prompt,
            system_instruction=system_instruction,
            json_mode=json_mode
        )

        response = validate_response(response, json_mode)

        record_provider("groq", agent_name)

        logger.info(
            "Agent '%s' completed using Groq.",
            agent_name
        )

        return response

    except Exception as groq_error:
        _current_provider.set(None)

        logger.error(
            "Both providers failed for agent '%s'.",
            agent_name
        )

        raise LLMProviderError(
            "All LLM providers failed.\n"
            f"Gemini error: {gemini_error_message}\n"
            f"Groq error: {groq_error}"
        ) from groq_error
