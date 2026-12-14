import asyncio
import json

from app.services.sql_agent import run_sql_agent


async def main():

    questions = [
        "Which product has the highest revenue?",
        "Show total revenue for each region.",
        "What is the average selling price of each product?"
    ]

    for question in questions:

        print("\nUSER QUESTION:")
        print(question)

        result = await run_sql_agent(question)

        print("\nSQL AGENT RESPONSE:")
        print(json.dumps(result, indent=4))

        print("=" * 70)


if __name__ == "__main__":
    asyncio.run(main())