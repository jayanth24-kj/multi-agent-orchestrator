
import asyncio
import pytest
import traceback

from unittest.mock import AsyncMock

from app.llm import provider


@pytest.fixture(autouse=True)
def reset_provider_tracking():
    provider.start_provider_tracking()
    yield


@pytest.mark.asyncio
async def test_gemini_primary_provider(monkeypatch):

    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(return_value='{"status": "success"}')
    )

    groq_mock = AsyncMock()

    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        groq_mock
    )

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="test_agent"
    )

    assert result == '{"status": "success"}'
    assert provider.get_last_used_provider() == "gemini"
    assert provider.get_provider_usage()["test_agent"] == "gemini"

    groq_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_groq_fallback_when_gemini_fails(monkeypatch):

    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(side_effect=RuntimeError("Gemini unavailable"))
    )

    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        AsyncMock(return_value='{"status": "success"}')
    )

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="fallback_agent"
    )

    assert result == '{"status": "success"}'
    assert provider.get_last_used_provider() == "groq"
    assert provider.get_provider_usage()["fallback_agent"] == "groq"


@pytest.mark.asyncio
async def test_both_providers_failing(monkeypatch):

    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(side_effect=RuntimeError("Gemini unavailable"))
    )

    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        AsyncMock(side_effect=RuntimeError("Groq unavailable"))
    )

    with pytest.raises(provider.LLMProviderError):
        await provider.generate_response(
            prompt="Test prompt",
            agent_name="error_agent"
        )

    assert provider.get_last_used_provider() is None


def test_valid_json_response():

    response = '{"status": "success"}'

    assert provider.validate_response(response, True) == response


def test_invalid_json_response():

    with pytest.raises(ValueError):
        provider.validate_response(
            "This is not JSON",
            True
        )


def test_json_array_is_rejected():

    with pytest.raises(ValueError):
        provider.validate_response(
            '[{"status": "success"}]',
            True
        )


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


def test_provider_usage_tracking():

    provider.start_provider_tracking()

    provider.record_provider("gemini", "sales_agent")
    provider.record_provider("groq", "sql_agent")

    assert provider.get_provider_usage() == {
        "sales_agent": "gemini",
        "sql_agent": "groq"
    }
@pytest.mark.asyncio
async def test_gemini_retries_transient_error_then_succeeds(monkeypatch):

    class APIError(Exception):
        status_code = 503

    gemini_mock = AsyncMock(
        side_effect=[
            APIError("Service unavailable"),
            '{"status": "success"}'
        ]
    )
    groq_mock = AsyncMock()
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="retry_agent"
    )

    assert result == '{"status": "success"}'
    assert gemini_mock.await_count == 2
    assert provider.get_last_used_provider() == "gemini"
    assert provider.get_provider_usage()["retry_agent"] == "gemini"
    sleep_mock.assert_awaited_once_with(1)
    groq_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_gemini_exhausts_retries_then_falls_back(monkeypatch):

    class APIError(Exception):
        status_code = 503

    gemini_mock = AsyncMock(
        side_effect=[
            APIError("Service unavailable 1"),
            APIError("Service unavailable 2"),
            APIError("Service unavailable 3")
        ]
    )
    groq_mock = AsyncMock(return_value='{"status": "success"}')
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="exhausted_retry_agent"
    )

    assert result == '{"status": "success"}'
    assert gemini_mock.await_count == 3
    assert provider.get_last_used_provider() == "groq"
    assert [call.args[0] for call in sleep_mock.await_args_list] == [1, 2]
    groq_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_non_retryable_gemini_error_is_not_retried(monkeypatch):

    class APIError(Exception):
        status_code = 401

    gemini_mock = AsyncMock(side_effect=APIError("Unauthorized"))
    groq_mock = AsyncMock()
    sleep_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)
    monkeypatch.setattr(provider.asyncio, "sleep", sleep_mock)

    with pytest.raises(provider.LLMProviderError):
        await provider.generate_response(
            prompt="Test prompt",
            agent_name="unauthorized_agent"
        )

    assert gemini_mock.await_count == 1
    groq_mock.assert_not_awaited()
    sleep_mock.assert_not_awaited()
    assert provider.get_last_used_provider() is None


def test_retryable_error_classification():

    class APIError(Exception):
        def __init__(self, status_code):
            self.status_code = status_code

    assert provider.is_retryable_error(APIError(408)) is True
    assert provider.is_retryable_error(APIError(429)) is True
    assert provider.is_retryable_error(APIError(503)) is True
    assert provider.is_retryable_error(APIError(500)) is True
    assert provider.is_retryable_error(APIError(599)) is True
    assert provider.is_retryable_error(APIError(600)) is False
    assert provider.is_retryable_error(APIError(400)) is False
    assert provider.is_retryable_error(APIError(401)) is False
    assert provider.is_retryable_error(RuntimeError("Unknown")) is False


def test_connection_errors_are_retryable():

    assert provider.is_retryable_error(TimeoutError()) is True
    assert provider.is_retryable_error(ConnectionError()) is True
    assert provider.is_retryable_error(asyncio.TimeoutError()) is True

@pytest.mark.asyncio
async def test_provider_errors_do_not_leak_sensitive_messages(monkeypatch, caplog):

    secret_gemini_message = "GEMINI_SECRET_TOKEN_123"
    secret_groq_message = "GROQ_SECRET_TOKEN_456"

    class APIError(Exception):
        status_code = 503

    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        AsyncMock(side_effect=APIError(secret_gemini_message))
    )

    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        AsyncMock(side_effect=RuntimeError(secret_groq_message))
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
        assert secret_gemini_message not in str(error)
        assert secret_groq_message not in str(error)
        assert secret_gemini_message not in formatted_traceback
        assert secret_groq_message not in formatted_traceback

    assert secret_gemini_message not in caplog.text
    assert secret_groq_message not in caplog.text
    assert "error_type=APIError" in caplog.text
    assert "status_code=503" in caplog.text
    assert provider.get_last_used_provider() is None


@pytest.mark.asyncio
async def test_non_retryable_provider_error_does_not_leak_sensitive_message(
    monkeypatch,
    caplog
):

    secret_message = "PRIVATE_API_CREDENTIAL_789"

    class APIError(Exception):
        status_code = 401

    gemini_mock = AsyncMock(side_effect=APIError(secret_message))
    groq_mock = AsyncMock()

    monkeypatch.setattr(provider, "generate_gemini_response", gemini_mock)
    monkeypatch.setattr(provider, "generate_groq_response", groq_mock)

    caplog.set_level("WARNING", logger="llm_provider")

    try:
        await provider.generate_response(
            prompt="Test prompt",
            agent_name="security_auth_test"
        )
        pytest.fail("Expected LLMProviderError.")
    except provider.LLMProviderError as error:
        formatted_traceback = traceback.format_exc()

        assert "non-retryable error" in str(error)
        assert secret_message not in str(error)
        assert secret_message not in formatted_traceback

    assert secret_message not in caplog.text
    assert "error_type=APIError" in caplog.text
    assert "status_code=401" in caplog.text
    gemini_mock.assert_awaited_once()
    groq_mock.assert_not_awaited()
    assert provider.get_last_used_provider() is None

# OPTIONAL PROVIDER CONFIGURATION TESTS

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


@pytest.mark.asyncio
async def test_unconfigured_gemini_falls_back_to_groq(monkeypatch):
    from app.llm import gemini_client

    monkeypatch.setattr(gemini_client, "client", None)
    monkeypatch.setattr(
        provider,
        "generate_gemini_response",
        gemini_client.generate_response
    )

    groq_mock = AsyncMock(return_value='{"status": "success"}')

    monkeypatch.setattr(
        provider,
        "generate_groq_response",
        groq_mock
    )

    result = await provider.generate_response(
        prompt="Test prompt",
        agent_name="missing_gemini_agent"
    )

    assert result == '{"status": "success"}'
    assert provider.get_last_used_provider() == "groq"
    assert provider.get_provider_usage()["missing_gemini_agent"] == "groq"
    groq_mock.assert_awaited_once()
