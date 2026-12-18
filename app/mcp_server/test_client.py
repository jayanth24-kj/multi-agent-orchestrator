import json
import os
from pathlib import Path
import sys

import pytest
from dotenv import dotenv_values
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def _build_mcp_test_environment():
    environment = os.environ.copy()

    explicit_test_config = all(
        environment.get(key)
        for key in (
            "ORCHESTRAI_READONLY_DB_HOST",
            "ORCHESTRAI_READONLY_DB_NAME",
            "ORCHESTRAI_READONLY_DB_USER",
            "ORCHESTRAI_READONLY_PASSWORD",
        )
    )

    if not explicit_test_config:
        docker_env_file = Path(__file__).resolve().parents[2] / ".env.docker"

        if not docker_env_file.is_file():
            raise RuntimeError(
                ".env.docker or explicit PostgreSQL test environment variables are required."
            )

        for key, value in dotenv_values(docker_env_file).items():
            if value is not None:
                environment.setdefault(key, value)

    required_password = (
        environment.get("ORCHESTRAI_READONLY_DB_PASSWORD")
        or environment.get("ORCHESTRAI_READONLY_PASSWORD")
    )

    if not required_password:
        raise RuntimeError(
            "A read-only PostgreSQL password is required for MCP integration tests."
        )

    environment.setdefault("ORCHESTRAI_READONLY_DB_HOST", "127.0.0.1")
    environment.setdefault("ORCHESTRAI_READONLY_DB_PORT", "5432")
    environment.setdefault("ORCHESTRAI_READONLY_DB_NAME", "orchestrai_business")
    environment.setdefault("ORCHESTRAI_READONLY_DB_USER", "orchestrai_readonly")
    environment["ORCHESTRAI_READONLY_DB_PASSWORD"] = required_password

    return environment


server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.mcp_server.server"],
    env=_build_mcp_test_environment(),
)


def parse_tool_payload(result):
    assert not result.isError

    for item in result.content:
        if hasattr(item, "text"):
            return json.loads(item.text)

    raise AssertionError("MCP tool returned no text payload")


@pytest.mark.asyncio
async def test_mcp_server_initializes():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            result = await session.initialize()
            assert result is not None


@pytest.mark.asyncio
async def test_mcp_server_lists_postgresql_tools():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.list_tools()
            tool_names = {tool.name for tool in result.tools}

            expected = {
                "fetch_order_sales",
                "fetch_sales_by_customer_state",
                "fetch_sales_by_warehouse_state",
                "execute_business_query",
                "execute_sales_query",
                "fetch_all_sales",
                "fetch_sales_by_region",
            }
            assert expected.issubset(tool_names)


@pytest.mark.asyncio
async def test_mcp_business_query_reads_postgresql():
    query = "SELECT COUNT(*) AS product_count FROM public.products"

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(
                "execute_business_query",
                arguments={"query": query},
            )

            payload = parse_tool_payload(result)

            assert payload["status"] == "ok"
            assert payload["columns"] == ["product_count"]
            assert payload["rows"][0]["product_count"] >= 0


@pytest.mark.asyncio
async def test_mcp_legacy_query_alias_uses_postgresql():
    query = "SELECT COUNT(*) AS order_count FROM public.orders"

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(
                "execute_sales_query",
                arguments={"query": query},
            )

            payload = parse_tool_payload(result)

            assert payload["status"] == "ok"
            assert payload["columns"] == ["order_count"]
