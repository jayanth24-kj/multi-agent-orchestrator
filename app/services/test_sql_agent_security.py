import traceback
from unittest.mock import AsyncMock, Mock

import pytest

import app.services.sql_agent as sql_agent


@pytest.mark.asyncio
async def test_sql_agent_database_error_does_not_leak_sql_or_error_details(
    monkeypatch,
    caplog
):
    question = "PRIVATE_QUESTION_TOKEN"
    generated_sql = "SELECT 'PRIVATE_SQL_TOKEN'"
    database_error = "PRIVATE_DATABASE_ERROR_TOKEN"

    def fake_execute(query):
        raise RuntimeError(database_error)

    monkeypatch.setattr(
        sql_agent, "generate_sql", AsyncMock(return_value=generated_sql)
    )
    monkeypatch.setattr(
        sql_agent, "execute_business_query", fake_execute
    )

    caplog.set_level("ERROR")

    with pytest.raises(RuntimeError) as captured:
        await sql_agent.run_sql_agent(question)

    formatted_traceback = "".join(
        traceback.format_exception(
            type(captured.value),
            captured.value,
            captured.value.__traceback__
        )
    )

    for secret in (question, generated_sql, database_error):
        assert secret not in caplog.text
        assert secret not in str(captured.value)
        assert secret not in formatted_traceback

    assert str(captured.value) == (
        "Unable to execute the generated SQL query."
    )
    assert captured.value.__cause__ is None
    assert captured.value.__suppress_context__ is True


@pytest.mark.asyncio
async def test_sql_agent_uses_postgresql_business_query_rows(monkeypatch):
    question = "Show total business sales."
    generated_sql = (
        "SELECT SUM(line_total) AS total_revenue "
        "FROM public.order_items"
    )
    rows = [{"total_revenue": "177585130.59"}]

    database_tool = Mock(return_value={
        "status": "ok",
        "columns": ["total_revenue"],
        "rows": rows,
        "row_count": 1
    })

    answer_generator = AsyncMock(return_value={
        "answer": "Total revenue is ?17,75,85,130.59.",
        "data": rows
    })

    monkeypatch.setattr(
        sql_agent, "generate_sql", AsyncMock(return_value=generated_sql)
    )
    monkeypatch.setattr(
        sql_agent, "execute_business_query", database_tool
    )
    monkeypatch.setattr(
        sql_agent, "generate_natural_language_answer", answer_generator
    )

    response = await sql_agent.run_sql_agent(question)

    database_tool.assert_called_once_with(generated_sql)
    answer_generator.assert_awaited_once_with(question, rows, None)

    assert response["question"] == question
    assert response["generated_sql"] == generated_sql
    assert response["answer"] == "Total revenue is ?17,75,85,130.59."
    assert response["total_records"] == 1
    assert response["data"] == rows


@pytest.mark.asyncio
async def test_sql_agent_rejects_malformed_database_response(monkeypatch):
    generated_sql = "SELECT * FROM public.products"

    database_tool = Mock(return_value={
        "status": "error",
        "rows": [{"secret": "MUST_NOT_REACH_ANSWER_GENERATOR"}]
    })
    answer_generator = AsyncMock()

    monkeypatch.setattr(
        sql_agent, "generate_sql", AsyncMock(return_value=generated_sql)
    )
    monkeypatch.setattr(
        sql_agent, "execute_business_query", database_tool
    )
    monkeypatch.setattr(
        sql_agent, "generate_natural_language_answer", answer_generator
    )

    with pytest.raises(RuntimeError) as captured:
        await sql_agent.run_sql_agent("Test malformed response")

    assert str(captured.value) == (
        "Unable to execute the generated SQL query."
    )
    assert captured.value.__cause__ is None
    assert captured.value.__suppress_context__ is True
    answer_generator.assert_not_awaited()


@pytest.mark.asyncio
async def test_sql_agent_rejects_non_dictionary_database_rows(monkeypatch):
    database_tool = Mock(return_value={
        "status": "ok",
        "rows": [{"valid": 1}, "INVALID_ROW"]
    })
    answer_generator = AsyncMock()

    monkeypatch.setattr(
        sql_agent, "generate_sql",
        AsyncMock(return_value="SELECT 1")
    )
    monkeypatch.setattr(
        sql_agent, "execute_business_query", database_tool
    )
    monkeypatch.setattr(
        sql_agent, "generate_natural_language_answer", answer_generator
    )

    with pytest.raises(RuntimeError):
        await sql_agent.run_sql_agent("Test invalid rows")

    answer_generator.assert_not_awaited()
