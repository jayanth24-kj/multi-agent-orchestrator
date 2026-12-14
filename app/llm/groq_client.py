
from groq import AsyncGroq

from app.config import settings


if not settings.GROQ_API_KEY:
    raise ValueError(
        "GROQ_API_KEY not found. Check your project .env file."
    )


client = AsyncGroq(api_key=settings.GROQ_API_KEY)

MODEL_NAME = settings.GROQ_MODEL


async def generate_response(
    prompt: str,
    system_instruction: str = "You are a precise AI assistant.",
    json_mode: bool = True
) -> str:

    if json_mode:
        system_instruction += (
            "\nReturn your response as one valid JSON object. "
            "Do not include Markdown code fences."
        )

    request_config = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "system",
                "content": system_instruction
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "max_completion_tokens": 2500
    }

    if json_mode:
        request_config["response_format"] = {
            "type": "json_object"
        }

    response = await client.chat.completions.create(
        **request_config
    )

    content = response.choices[0].message.content

    if not content or not content.strip():
        raise ValueError("Groq returned an empty response.")

    return content
