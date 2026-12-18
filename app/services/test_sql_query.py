import asyncio
import json

import pytest

from app.services.sql_query_service import generate_sql


@pytest.mark.asyncio
async def test_generate_sql_distinguishes_quantity_from_revenue(monkeypatch):

    captured = {}

    expected_sql = (
        "SELECT p.name AS product, SUM(oi.quantity) AS units_sold "
        "FROM public.order_items AS oi "
        "JOIN public.orders AS o ON o.id = oi.order_id "
        "JOIN public.customers AS c ON c.id = o.customer_id "
        "JOIN public.products AS p ON p.id = oi.product_id "
        "WHERE LOWER(TRIM(c.state)) = LOWER('Maharashtra') "
        "GROUP BY p.name "
        "ORDER BY units_sold DESC, p.name "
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
        "Show customer-state sales for Maharashtra and which product sold the most units?"
    )

    assert generated_sql == expected_sql
    assert captured["agent_name"] == "sql_agent"

    prompt = captured["prompt"]

    assert "public.order_items" in prompt
    assert "public.customers" in prompt
    assert "public.warehouses" in prompt
    assert "SUM(order_items.line_total)" in prompt
    assert "SUM(order_items.quantity)" in prompt
    assert "Never confuse the two" in prompt
    assert "Customer-state sales and warehouse-state sales are separate dimensions" in prompt
    assert "There is no sales table and no region column" in prompt
    assert "Do not substitute customer state for warehouse state" in prompt


async def main():

    questions = [
        "Which product has the highest revenue?",
        "Show customer-state sales for Maharashtra.",
        "Show warehouse-state sales for Karnataka.",
        "What is the average revenue per unit for each product?"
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