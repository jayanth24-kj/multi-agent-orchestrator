
import asyncio

from app.llm.gemini_client import generate_response


async def main():
    print("Testing Gemini API...\n")

    response = await generate_response(
        prompt="Explain what a multi-agent AI system is in 3 sentences."
    )

    print("GEMINI RESPONSE:")
    print(response)


if __name__ == "__main__":
    asyncio.run(main())
