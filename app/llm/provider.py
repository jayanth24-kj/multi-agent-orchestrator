import asyncio
import json
import logging
from contextvars import ContextVar

from app.config import settings
from app.llm.nvidia_client import generate_response as generate_nvidia_response
from app.llm.groq_client import generate_response as generate_groq_response
from app.llm.gemini_client import generate_response as generate_gemini_response


logger = logging.getLogger("llm_provider")

_current_provider = ContextVar("current_llm_provider", default=None)
_provider_usage = ContextVar("llm_provider_usage", default=None)

MAX_PROVIDER_ATTEMPTS = 3
RETRY_BASE_DELAY_SECONDS = 1


class LLMProviderError(Exception):
    """Raised when all configured LLM providers fail."""


def start_provider_tracking():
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
            raise ValueError("LLM returned invalid JSON.") from error

        if not isinstance(parsed, dict):
            raise ValueError("Expected a JSON object.")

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


async def _attempt_provider(
    provider_name,
    generate,
    prompt,
    system_instruction,
    json_mode,
    agent_name,
    reasoning_effort=None
):
    for attempt in range(MAX_PROVIDER_ATTEMPTS):
        try:
            logger.info(
                "Agent '%s' attempting %s | attempt=%s/%s",
                agent_name,
                provider_name,
                attempt + 1,
                MAX_PROVIDER_ATTEMPTS
            )

            provider_kwargs = {
                "prompt": prompt,
                "system_instruction": system_instruction,
                "json_mode": json_mode
            }

            if provider_name == "nvidia" and reasoning_effort is not None:
                provider_kwargs["reasoning_effort"] = reasoning_effort

            response = await generate(**provider_kwargs)

            response = validate_response(response, json_mode)
            record_provider(provider_name, agent_name)

            logger.info(
                "Agent '%s' completed using %s.",
                agent_name,
                provider_name
            )
            return response

        except Exception as error:
            status_code = getattr(error, "status_code", "unknown")

            logger.warning(
                "%s failed for agent '%s' | attempt=%s/%s | "
                "error_type=%s | status_code=%s",
                provider_name,
                agent_name,
                attempt + 1,
                MAX_PROVIDER_ATTEMPTS,
                type(error).__name__,
                status_code
            )

            if is_non_retryable_error(error):
                break

            if not is_retryable_error(error):
                break

            if attempt < MAX_PROVIDER_ATTEMPTS - 1:
                delay = RETRY_BASE_DELAY_SECONDS * (2 ** attempt)
                await asyncio.sleep(delay)

    return None


async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = True,
    agent_name: str = "unknown",
    reasoning_effort: str | None = None
) -> str:

    _current_provider.set(None)

    providers = [
        ("nvidia", generate_nvidia_response, True),
        ("groq", generate_groq_response, True),
        ("gemini", generate_gemini_response, bool(settings.GEMINI_API_KEY))
    ]

    for provider_name, generate, enabled in providers:
        if not enabled:
            continue

        response = await _attempt_provider(
            provider_name,
            generate,
            prompt,
            system_instruction,
            json_mode,
            agent_name,
            reasoning_effort=(
                reasoning_effort if provider_name == "nvidia" else None
            )
        )

        if response is not None:
            return response

    _current_provider.set(None)

    logger.error(
        "All configured LLM providers failed for agent '%s'.",
        agent_name
    )

    raise LLMProviderError(
        "All configured LLM providers failed. "
        "Check server logs for safe diagnostic details."
    ) from None
