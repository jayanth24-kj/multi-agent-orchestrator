import traceback
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import app.services.sql_agent as sql_agent


class FakeSession:

    def __init__(self, error=None, result=None):
        self.error = error
        self.result = result

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, exc_tb):
        return False

    async def initialize(self):
        return None

    async def call_tool(self, *args, **kwargs):
        if self.error:
            raise self.error
        return self.result


@asynccontextmanager
async def fake_stdio_client(server_params):
    yield object(), object()


@pytest.mark.asyncio
async def test_sql_agent_mcp_error_does_not_leak_sql_or_error_details(
    monkeypatch,
    caplog
):
    question = "PRIVATE_QUESTION_TOKEN"
    generated_sql = "SELECT 'PRIVATE_SQL_TOKEN'"
    database_error = "PRIVATE_DATABASE_ERROR_TOKEN"

    result = SimpleNamespace(
        isError=True,
        content=[SimpleNamespace(text=database_error)]
    )

    monkeypatch.setattr(
        sql_agent,
        "generate_sql",
        AsyncMock(return_value=generated_sql)
    )
    monkeypatch.setattr(sql_agent, "stdio_client", fake_stdio_client)
    monkeypatch.setattr(
        sql_agent,
        "ClientSession",
        lambda *args: FakeSession(result=result)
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
async def test_sql_agent_transport_error_does_not_leak_exception_details(
    monkeypatch,
    caplog
):
    question = "PRIVATE_TRANSPORT_QUESTION_TOKEN"
    generated_sql = "SELECT 'PRIVATE_TRANSPORT_SQL_TOKEN'"
    transport_error = "PRIVATE_TRANSPORT_ERROR_TOKEN"

    monkeypatch.setattr(
        sql_agent,
        "generate_sql",
        AsyncMock(return_value=generated_sql)
    )
    monkeypatch.setattr(sql_agent, "stdio_client", fake_stdio_client)
    monkeypatch.setattr(
        sql_agent,
        "ClientSession",
        lambda *args: FakeSession(
            error=RuntimeError(transport_error)
        )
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

    for secret in (question, generated_sql, transport_error):
        assert secret not in caplog.text
        assert secret not in str(captured.value)
        assert secret not in formatted_traceback

    assert str(captured.value) == (
        "Unable to execute the generated SQL query."
    )
    assert captured.value.__cause__ is None
    assert captured.value.__suppress_context__ is True