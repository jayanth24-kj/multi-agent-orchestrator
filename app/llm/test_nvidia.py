import httpx
import pytest

from app.llm import nvidia_client


class FakeResponse:

    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self._data = data or {
            "choices": [
                {"message": {"content": '{"status": "success"}'}}
            ]
        }

    def json(self):
        return self._data


class FakeAsyncClient:

    response = FakeResponse()
    error = None
    captured = {}

    def __init__(self, *args, **kwargs):
        self.captured["client_options"] = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, headers=None, json=None):
        self.captured["url"] = url
        self.captured["headers"] = headers
        self.captured["payload"] = json

        if self.error:
            raise self.error

        return self.response


@pytest.fixture(autouse=True)
def reset_fake_client():
    FakeAsyncClient.response = FakeResponse()
    FakeAsyncClient.error = None
    FakeAsyncClient.captured = {}


@pytest.mark.asyncio
async def test_nvidia_client_builds_openai_compatible_request(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_MODEL",
        "nvidia/nemotron-3.5-super-vl-120b-a12b"
    )
    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_REASONING_EFFORT",
        "high"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    result = await nvidia_client.generate_response(
        prompt="Test prompt",
        system_instruction="Test system instruction",
        json_mode=True
    )

    assert result == '{"status": "success"}'

    assert FakeAsyncClient.captured["url"] == (
        "https://integrate.api.nvidia.com/v1/chat/completions"
    )

    headers = FakeAsyncClient.captured["headers"]
    assert headers["Authorization"] == "Bearer test-nvidia-key"
    assert headers["Content-Type"] == "application/json"

    payload = FakeAsyncClient.captured["payload"]
    assert payload["model"] == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert payload["reasoning_effort"] == "high"
    assert payload["stream"] is False
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["messages"][0]["role"] == "system"
    assert payload["messages"][1]["content"] == "Test prompt"


@pytest.mark.asyncio
async def test_nvidia_client_handles_missing_api_key(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        None
    )

    with pytest.raises(
        RuntimeError,
        match="NVIDIA provider is not configured"
    ):
        await nvidia_client.generate_response("Test prompt")


@pytest.mark.asyncio
async def test_nvidia_client_maps_http_error_to_safe_exception(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    FakeAsyncClient.response = FakeResponse(status_code=429)

    with pytest.raises(nvidia_client.NVIDIAAPIError) as error:
        await nvidia_client.generate_response("Test prompt")

    assert error.value.status_code == 429
    assert "test-nvidia-key" not in str(error.value)


@pytest.mark.asyncio
async def test_nvidia_client_maps_timeout(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    FakeAsyncClient.error = httpx.ReadTimeout("Sensitive timeout details")

    with pytest.raises(nvidia_client.NVIDIAAPIError) as error:
        await nvidia_client.generate_response("Test prompt")

    assert error.value.status_code == 408
    assert "Sensitive timeout details" not in str(error.value)


@pytest.mark.asyncio
async def test_nvidia_client_rejects_invalid_response(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    FakeAsyncClient.response = FakeResponse(data={"unexpected": "response"})

    with pytest.raises(RuntimeError, match="NVIDIA returned an invalid response"):
        await nvidia_client.generate_response("Test prompt")


@pytest.mark.asyncio
async def test_nvidia_client_rejects_empty_content(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    FakeAsyncClient.response = FakeResponse(
        data={"choices": [{"message": {"content": "  "}}]}
    )

    with pytest.raises(ValueError, match="NVIDIA returned an empty response"):
        await nvidia_client.generate_response("Test prompt")


@pytest.mark.asyncio
async def test_nvidia_client_text_mode_omits_json_response_format(monkeypatch):

    monkeypatch.setattr(
        nvidia_client.settings,
        "NVIDIA_API_KEY",
        "test-nvidia-key"
    )
    monkeypatch.setattr(
        nvidia_client.httpx,
        "AsyncClient",
        FakeAsyncClient
    )

    FakeAsyncClient.response = FakeResponse(
        data={"choices": [{"message": {"content": "Plain text response"}}]}
    )

    result = await nvidia_client.generate_response(
        prompt="Test prompt",
        json_mode=False
    )

    assert result == "Plain text response"
    assert "response_format" not in FakeAsyncClient.captured["payload"]
