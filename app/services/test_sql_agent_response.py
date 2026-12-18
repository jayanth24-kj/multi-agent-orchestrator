import pytest
from unittest.mock import AsyncMock

import app.services.sql_agent as sql_agent


@pytest.mark.asyncio
async def test_response_generation_uses_sql_rows_without_llm(monkeypatch):
    rows = [
        {
            "category": "Laptops",
            "total_revenue": 319689226.01,
            "total_units_sold": 3209,
            "average_revenue_per_unit": 99622.69
        },
        {
            "category": "Beverages",
            "total_revenue": 1042828.40,
            "total_units_sold": 2388,
            "average_revenue_per_unit": 436.70
        }
    ]

    llm = AsyncMock()
    monkeypatch.setattr(sql_agent, "generate_response", llm)

    result = await sql_agent.generate_natural_language_answer(
        "Show revenue by category.",
        rows
    )

    assert "Laptops" in result["answer"]
    assert "Beverages" in result["answer"]
    assert "\u20b931,96,89,226.01" in result["answer"]
    assert "\u20b910,42,828.40" in result["answer"]
    assert "3,209" in result["answer"]
    assert result["data"] is rows
    llm.assert_not_awaited()


@pytest.mark.asyncio
async def test_response_generation_handles_empty_results(monkeypatch):
    llm = AsyncMock()
    monkeypatch.setattr(sql_agent, "generate_response", llm)

    result = await sql_agent.generate_natural_language_answer(
        "Show revenue.",
        []
    )

    assert result == {
        "answer": "No matching records were found for your question.",
        "data": []
    }
    llm.assert_not_awaited()


@pytest.mark.asyncio
async def test_response_generation_rejects_invalid_rows():
    with pytest.raises(ValueError, match="dictionary records"):
        await sql_agent.generate_natural_language_answer(
            "Show revenue.",
            ["invalid row"]
        )


@pytest.mark.asyncio
async def test_response_generation_preserves_original_sql_data():
    rows = [{"total_revenue": "177585130.59"}]

    result = await sql_agent.generate_natural_language_answer(
        "Show total revenue.",
        rows
    )

    assert result["data"] is rows
    assert "\u20b917,75,85,130.59" in result["answer"]
