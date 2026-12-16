import asyncio
import json

import pytest

from app.services.sql_query_service import generate_sql


@pytest.mark.asyncio
async def test_generate_sql_distinguishes_quantity_from_revenue(monkeypatch):

    captured = {}

    expected_sql = (
        "SELECT product, SUM(quantity) AS units_sold "
        "FROM sales "
        "WHERE LOWER(region) = LOWER('East') "
        "GROUP BY product "
        "ORDER BY units_sold DESC "
        "LIMIT 1"
    )

    async def fake_generate_response(prompt, agent_name=None):
        captured["prompt"] = prompt
        captured["agent_name"] = agent_name
        return json.dumps({"sql": expected_sql})

    monkeypatch.setattr(
        "app.services.sql_query_service.generate_response",
        fake_generate_response
    )

    generated_sql = await generate_sql(
        "Show me the sales for East region and which product is maximum sold?"
    )

    assert generated_sql == expected_sql
    assert captured["agent_name"] == "sql_agent"
    assert "SUM(quantity)" in captured["prompt"]
    assert "NOT by revenue" in captured["prompt"]
    assert "SAME region filter" in captured["prompt"]
    assert "top_product_units_sold" in captured["prompt"]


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