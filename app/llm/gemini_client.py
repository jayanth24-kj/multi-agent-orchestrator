
from google import genai
from google.genai import types

from app.config import settings


client = (
    genai.Client(api_key=settings.GEMINI_API_KEY)
    if settings.GEMINI_API_KEY
    else None
)

MODEL_NAME = settings.GEMINI_MODEL


async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = False
) -> str:

    if client is None:
        raise RuntimeError("Gemini provider is not configured.") from None

    config = types.GenerateContentConfig(
        system_instruction=system_instruction,
        temperature=0.2,
        max_output_tokens=2500,
        response_mime_type=(
            "application/json" if json_mode else "text/plain"
        )
    )

    response = await client.aio.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=config
    )

    content = response.text

    if not content or not content.strip():
        raise ValueError("Gemini returned an empty response.")

    return content
