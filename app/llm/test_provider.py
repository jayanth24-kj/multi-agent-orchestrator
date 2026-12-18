import asyncio
import traceback

import pytest
from unittest.mock import AsyncMock

from app.llm import provider


@pytest.fixture(autouse=True)
def reset_provider_tracking():
    provider.start_provider_tracking()
    yield


@pytest.mark.asyncio
async def test_nvidia_is_primary_provider(monkeypatch):

    nvidia_mock = AsyncMock(return_value='{"status": "success"}')
    groq_mock = AsyncMock()
    gemini_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="primary_agent"
    )

    assert result == '{"status": "success"}'
    assert provider.get_last_used_provider() == "nvidia"
    assert provider.get_provider_usage()["primary_agent"] == "nvidia"

    nvidia_mock.assert_awaited_once()
    groq_mock.assert_not_awaited()
    gemini_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_nvidia_retries_transient_error_then_succeeds(monkeypatch):

    class APIError(Exception):
        status_code = 503

    nvidia_mock = AsyncMock(
        side_effect=[
            APIError("Service unavailable"),
            '{"status": "success"}'
        ]
    )
    groq_mock = AsyncMock()
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="nvidia_retry_agent"
    )

    assert result == '{"status": "success"}'
    assert nvidia_mock.await_count == 2
    assert provider.get_last_used_provider() == "nvidia"
    assert [call.args[0] for call in sleep_mock.await_args_list] == [1]
    groq_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_nvidia_exhausts_retries_then_falls_back_to_groq(monkeypatch):

    class APIError(Exception):
        status_code = 503

    nvidia_mock = AsyncMock(
        side_effect=[
            APIError("Unavailable 1"),
            APIError("Unavailable 2"),
            APIError("Unavailable 3")
        ]
    )
    groq_mock = AsyncMock(return_value='{"status": "success"}')
    gemini_mock = AsyncMock()
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="groq_fallback_agent"
    )

    assert result == '{"status": "success"}'
    assert nvidia_mock.await_count == 3
    groq_mock.assert_awaited_once()
    gemini_mock.assert_not_awaited()
    assert provider.get_last_used_provider() == "groq"
    assert [call.args[0] for call in sleep_mock.await_args_list] == [1, 2]


@pytest.mark.asyncio
async def test_nvidia_non_retryable_error_falls_back_without_retry(monkeypatch):

    class APIError(Exception):
        status_code = 401

    nvidia_mock = AsyncMock(side_effect=APIError("Unauthorized"))
    groq_mock = AsyncMock(return_value='{"status": "success"}')
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="auth_fallback_agent"
    )

    assert result == '{"status": "success"}'
    nvidia_mock.assert_awaited_once()
    groq_mock.assert_awaited_once()
    sleep_mock.assert_not_awaited()
    assert provider.get_last_used_provider() == "groq"


@pytest.mark.asyncio
async def test_gemini_is_used_as_optional_tertiary_fallback(monkeypatch):

    monkeypatch.setattr(provider.settings, "GEMINI_API_KEY", "test-key")

    nvidia_mock = AsyncMock(side_effect=RuntimeError("NVIDIA unavailable"))
    groq_mock = AsyncMock(side_effect=RuntimeError("Groq unavailable"))
    gemini_mock = AsyncMock(return_value='{"status": "success"}')

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="gemini_fallback_agent"
    )

    assert result == '{"status": "success"}'
    nvidia_mock.assert_awaited_once()
    groq_mock.assert_awaited_once()
    gemini_mock.assert_awaited_once()
    assert provider.get_last_used_provider() == "gemini"


@pytest.mark.asyncio
async def test_gemini_is_skipped_when_not_configured(monkeypatch):

    monkeypatch.setattr(provider.settings, "GEMINI_API_KEY", None)

    nvidia_mock = AsyncMock(side_effect=RuntimeError("NVIDIA unavailable"))
    groq_mock = AsyncMock(return_value='{"status": "success"}')
    gemini_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_nvidia_response", nvidia_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="optional_gemini_agent"
    )

    assert result == '{"status": "success"}'
    groq_mock.assert_awaited_once()
    gemini_mock.assert_not_awaited()
    assert provider.get_last_used_provider() == "groq"


@pytest.mark.asyncio
async def test_all_configured_providers_failing(monkeypatch):

    monkeypatch.setattr(provider.settings, "GEMINI_API_KEY", "test-key")

    monkeypatch.setattr(
        provider,
        "generate_nvidia_response",
        AsyncMock(side_effect=RuntimeError("NVIDIA unavailable"))
    )
    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        AsyncMock(side_effect=RuntimeError("Groq unavailable"))
    )
    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(side_effect=RuntimeError("Gemini unavailable"))
    )

    with pytest.raises(provider.LLMProviderError):
        await provider.generate_response(
            prompt="Test prompt",
            agent_name="all_failed_agent"
        )

    assert provider.get_last_used_provider() is None


def test_valid_json_response():
    response = '{"status": "success"}'
    assert provider.validate_response(response, True) == response


def test_invalid_json_response():
    with pytest.raises(ValueError):
        provider.validate_response("This is not JSON", True)


def test_json_array_is_rejected():
    with pytest.raises(ValueError):
        provider.validate_response('[{"status": "success"}]', True)


def test_empty_response_is_rejected():
    with pytest.raises(ValueError):
        provider.validate_response("", True)


def test_non_retryable_error():

    class APIError(Exception):
        status_code = 401

    assert provider.is_non_retryable_error(APIError()) is True


def test_retryable_error():

    class APIError(Exception):
        status_code = 503

    assert provider.is_non_retryable_error(APIError()) is False


def test_retryable_error_classification():

    class APIError(Exception):
        def __init__(self, status_code):
            self.status_code = status_code

    assert provider.is_retryable_error(APIError(408)) is True
    assert provider.is_retryable_error(APIError(429)) is True
    assert provider.is_retryable_error(APIError(500)) is True
    assert provider.is_retryable_error(APIError(503)) is True
    assert provider.is_retryable_error(APIError(599)) is True
    assert provider.is_retryable_error(APIError(600)) is False
    assert provider.is_retryable_error(APIError(400)) is False
    assert provider.is_retryable_error(APIError(401)) is False
    assert provider.is_retryable_error(RuntimeError("Unknown")) is False


def test_connection_errors_are_retryable():
    assert provider.is_retryable_error(TimeoutError()) is True
    assert provider.is_retryable_error(ConnectionError()) is True
    assert provider.is_retryable_error(asyncio.TimeoutError()) is True


def test_provider_usage_tracking():

    provider.start_provider_tracking()

    provider.record_provider("nvidia", "sales_agent")
    provider.record_provider("groq", "sql_agent")

    assert provider.get_provider_usage() == {
        "sales_agent": "nvidia",
        "sql_agent": "groq"
    }


@pytest.mark.asyncio
async def test_provider_errors_do_not_leak_sensitive_messages(
    monkeypatch,
    caplog
):

    secret_nvidia = "NVIDIA_SECRET_TOKEN_123"
    secret_groq = "GROQ_SECRET_TOKEN_456"
    secret_gemini = "GEMINI_SECRET_TOKEN_789"

    monkeypatch.setattr(provider.settings, "GEMINI_API_KEY", "test-key")

    class APIError(Exception):
        status_code = 503

    monkeypatch.setattr(
        provider,
        "generate_nvidia_response",
        AsyncMock(side_effect=APIError(secret_nvidia))
    )
    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        AsyncMock(side_effect=RuntimeError(secret_groq))
    )
    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(side_effect=RuntimeError(secret_gemini))
    )

    caplog.set_level("WARNING", logger="llm_provider")

    try:
        await provider.generate_response(
            prompt="Test prompt",
            agent_name="security_test_agent"
        )
        pytest.fail("Expected LLMProviderError.")
    except provider.LLMProviderError as error:
        formatted_traceback = traceback.format_exc()

        assert "All configured LLM providers failed." in str(error)

        for secret in (secret_nvidia, secret_groq, secret_gemini):
            assert secret not in str(error)
            assert secret not in formatted_traceback
            assert secret not in caplog.text

    assert provider.get_last_used_provider() is None


@pytest.mark.asyncio
async def test_nvidia_client_handles_missing_api_key(monkeypatch):

    from app.llm import nvidia_client

    monkeypatch.setattr(nvidia_client.settings, "NVIDIA_API_KEY", None)

    with pytest.raises(RuntimeError, match="NVIDIA provider is not configured"):
        await nvidia_client.generate_response("Test prompt")


@pytest.mark.asyncio
async def test_gemini_client_handles_missing_api_key(monkeypatch):

    from app.llm import gemini_client

    monkeypatch.setattr(gemini_client, "client", None)

    with pytest.raises(RuntimeError, match="Gemini provider is not configured"):
        await gemini_client.generate_response("Test prompt")


@pytest.mark.asyncio
async def test_groq_client_handles_missing_api_key(monkeypatch):

    from app.llm import groq_client

    monkeypatch.setattr(groq_client, "client", None)

    with pytest.raises(RuntimeError, match="Groq provider is not configured"):
        await groq_client.generate_response("Test prompt")
