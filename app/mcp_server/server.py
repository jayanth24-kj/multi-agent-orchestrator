"""PostgreSQL business-data MCP server."""

from mcp.server.fastmcp import FastMCP

from app.tools.sql_tools import (
    execute_business_query as execute_business_query_tool,
    get_order_sales,
    get_sales_by_customer_state,
    get_sales_by_warehouse_state,
    get_sales_by_region,
    get_sales_data,
)


mcp = FastMCP("ORCHESTRAI Business Data MCP Server")


@mcp.tool()
def fetch_order_sales():
    """Fetch order-item sales records from PostgreSQL."""
    return get_order_sales()


@mcp.tool()
def fetch_sales_by_customer_state(state: str | None = None):
    """Get order sales grouped by customer state."""
    return get_sales_by_customer_state(state=state)


@mcp.tool()
def fetch_sales_by_warehouse_state(state: str | None = None):
    """Get order sales grouped by warehouse state."""
    return get_sales_by_warehouse_state(state=state)


@mcp.tool()
def execute_business_query(query: str):
    """Execute validated read-only SQL against PostgreSQL business tables."""
    return execute_business_query_impl(query)


def execute_business_query_impl(query: str):
    return execute_business_query_tool(query)


@mcp.tool()
def execute_sales_query(query: str):
    """Temporary compatibility alias for the PostgreSQL read-only SQL tool."""
    return execute_business_query_impl(query)


@mcp.tool()
def fetch_all_sales():
    """Temporary compatibility alias returning PostgreSQL order-item sales."""
    return get_sales_data()


@mcp.tool()
def fetch_sales_by_region(region: str | None = None):
    """Deprecated: use customer-state or warehouse-state sales tools."""
    return get_sales_by_region(region=region)


if __name__ == "__main__":
    mcp.run(transport="stdio")
