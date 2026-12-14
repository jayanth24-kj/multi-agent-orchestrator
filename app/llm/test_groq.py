
import asyncio
import json

from app.llm.groq_client import generate_response


async def main():

    prompt = """
    Calculate revenue for each product.

    Laptop: 605000
    Mobile: 360000
    Tablet: 396000

    Return JSON containing:
    product_revenue,
    highest_revenue_product,
    highest_revenue.
    """

    response = await generate_response(prompt)

    print("\nGROQ RESPONSE:")

    print(json.dumps(json.loads(response), indent=4))


if __name__ == "__main__":
    asyncio.run(main())
