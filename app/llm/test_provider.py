
import pytest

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
