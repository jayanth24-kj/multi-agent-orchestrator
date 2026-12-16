
import asyncio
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


def is_retryable_error(error: Exception) -> bool:
    status_code = getattr(error, "status_code", None)

    if status_code is not None:
        return (
            status_code in (408, 429)
            or 500 <= status_code <= 599
        )

    return isinstance(
        error,
        (TimeoutError, ConnectionError, asyncio.TimeoutError)
    )


MAX_GEMINI_ATTEMPTS = 3
GEMINI_RETRY_BASE_DELAY_SECONDS = 1

async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = True,
    agent_name: str = "unknown"
) -> str:

    _current_provider.set(None)
    # Provider errors are logged using safe metadata only.

    # Primary provider: Gemini with bounded retries.
    for attempt in range(MAX_GEMINI_ATTEMPTS):

        try:
            logger.info(
                "Agent '%s' attempting Gemini | attempt=%s/%s",
                agent_name,
                attempt + 1,
                MAX_GEMINI_ATTEMPTS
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


            logger.warning(
                "Gemini failed for agent '%s' | attempt=%s/%s | error_type=%s | status_code=%s",
                agent_name,
                attempt + 1,
                MAX_GEMINI_ATTEMPTS,
                type(error).__name__,
                getattr(error, "status_code", "unknown")
            )

            if is_non_retryable_error(error):
                raise LLMProviderError(
                    "Gemini returned a non-retryable error."
                ) from None

            if not is_retryable_error(error):
                break

            if attempt < MAX_GEMINI_ATTEMPTS - 1:
                delay = GEMINI_RETRY_BASE_DELAY_SECONDS * (2 ** attempt)

                logger.warning(
                    "Retrying Gemini for agent '%s' in %.1f seconds.",
                    agent_name,
                    delay
                )

                await asyncio.sleep(delay)

    # Fallback provider: Groq.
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
            "All configured LLM providers failed. Check server logs for safe diagnostic details."
        ) from None