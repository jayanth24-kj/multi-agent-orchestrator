
import json

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


server_params = StdioServerParameters(
    command="python",
    args=["-m", "app.mcp_server.server"],
    env=None
)


def parse_tool_records(result):
    assert not result.isError

    records = []

    for item in result.content:
        if hasattr(item, "text"):
            parsed = json.loads(item.text)

            if isinstance(parsed, list):
                records.extend(parsed)
            else:
                records.append(parsed)

    return records


@pytest.mark.asyncio
async def test_mcp_server_initializes():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            result = await session.initialize()
            assert result is not None


@pytest.mark.asyncio
async def test_mcp_server_lists_expected_tools():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.list_tools()

            tool_names = {tool.name for tool in result.tools}

            assert "fetch_all_sales" in tool_names
            assert "fetch_sales_by_region" in tool_names
            assert "execute_sales_query" in tool_names


@pytest.mark.asyncio
async def test_mcp_fetch_all_sales():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "fetch_all_sales",
                arguments={}
            )

            records = parse_tool_records(result)

            assert len(records) == 10
            assert records[0]["product"] == "Laptop"


@pytest.mark.asyncio
async def test_mcp_fetch_sales_by_region():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "fetch_sales_by_region",
                arguments={}
            )

            records = parse_tool_records(result)

            assert len(records) == 4

            regions = {
                record["region"] for record in records
            }

            assert regions == {"North", "South", "East", "West"}


@pytest.mark.asyncio
async def test_mcp_execute_sales_query():
    query = """
        SELECT
            product,
            SUM(quantity * unit_price) AS total_revenue
        FROM sales
        GROUP BY product
        ORDER BY total_revenue DESC
    """

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "execute_sales_query",
                arguments={"query": query}
            )

            records = parse_tool_records(result)

            assert len(records) == 3
            assert records[0]["product"] == "Laptop"
            assert records[0]["total_revenue"] == 1925000

@pytest.mark.asyncio
async def test_mcp_fetch_sales_by_region_filters_south():
    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            result = await session.call_tool(
                "fetch_sales_by_region",
                arguments={"region": "South"}
            )

            records = parse_tool_records(result)

            assert len(records) == 1
            assert records[0]["region"] == "South"
