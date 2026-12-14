import asyncio

from app.services.sql_query_service import generate_sql


async def main():

    questions = [
        "Which product has the highest revenue?",
        "Show total revenue for each region.",
        "What is the average selling price of each product?"
    ]

    for question in questions:

        print("\nUSER QUESTION:")
        print(question)

        sql = await generate_sql(question)

        print("\nGENERATED SQL:")
        print(sql)

        print("-" * 60)


if __name__ == "__main__":
    asyncio.run(main())