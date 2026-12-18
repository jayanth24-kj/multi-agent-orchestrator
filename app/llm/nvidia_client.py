import httpx

from app.config import settings


API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
TIMEOUT_SECONDS = 120.0


class NVIDIAAPIError(Exception):
    def __init__(self, status_code):
        self.status_code = status_code
        super().__init__("NVIDIA API request failed.")


async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = True,
    reasoning_effort: str | None = None
) -> str:

    if not settings.NVIDIA_API_KEY:
        raise RuntimeError("NVIDIA provider is not configured.") from None

    if json_mode:
        system_instruction += (
            "\nReturn your response as one valid JSON object. "
            "Do not include Markdown code fences."
        )

    payload = {
        "model": settings.NVIDIA_MODEL,
        "messages": [
            {"role": "system", "content": system_instruction},
            {"role": "user", "content": prompt}
        ],
        "temperature": 1.0,
        "max_tokens": 8192,
        "reasoning_effort": reasoning_effort or settings.NVIDIA_REASONING_EFFORT,
        "stream": False
    }

    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {settings.NVIDIA_API_KEY}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
            response = await client.post(
                API_URL,
                headers=headers,
                json=payload
            )

        if response.status_code >= 400:
            raise NVIDIAAPIError(response.status_code) from None

        data = response.json()
        content = data["choices"][0]["message"]["content"]

    except httpx.TimeoutException:
        raise NVIDIAAPIError(408) from None
    except httpx.TransportError:
        raise NVIDIAAPIError(503) from None
    except NVIDIAAPIError:
        raise
    except (ValueError, KeyError, IndexError, TypeError):
        raise RuntimeError(
            "NVIDIA returned an invalid response."
        ) from None

    if not isinstance(content, str) or not content.strip():
        raise ValueError("NVIDIA returned an empty response.")

    return content
