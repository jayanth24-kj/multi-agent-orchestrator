import logging

from mcp.server.fastmcp import FastMCP

from app.tools.sql_tools import (
    get_sales_data,
    get_sales_by_region,
    execute_readonly_query
)


logger = logging.getLogger(__name__)

mcp = FastMCP("Sales Analytics MCP Server")


@mcp.tool()
def fetch_all_sales():
    """Fetch all sales transactions with calculated revenue."""
    return get_sales_data()


@mcp.tool()
def fetch_sales_by_region(region: str | None = None):
    """Get sales grouped by region, optionally filtered to one region."""
    logger.info("MCP received region argument | region=%r", region)
    result = get_sales_by_region(region=region)
    logger.info("MCP region result | region=%r | records=%s", region, len(result))
    return result



@mcp.tool()
def execute_sales_query(query: str):
    """Execute a read-only SQL query against the sales table."""
    return execute_readonly_query(query)


if __name__ == "__main__":
    mcp.run(transport="stdio")
