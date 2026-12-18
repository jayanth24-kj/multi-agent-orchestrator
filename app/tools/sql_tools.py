"""PostgreSQL-backed business data tools for ORCHESTRAI."""

from app.database.readonly_sql import (
    execute_readonly_query as _execute_readonly_query,
)


def execute_business_query(query: str) -> dict:
    """Execute a validated read-only query against PostgreSQL."""
    return _execute_readonly_query(query)


def _rows_from_query(query: str) -> list[dict]:
    result = execute_business_query(query)

    if not isinstance(result, dict) or result.get("status") != "ok":
        raise RuntimeError("PostgreSQL query returned an invalid result.")

    rows = result.get("rows")
    if not isinstance(rows, list):
        raise RuntimeError("PostgreSQL query returned an invalid row collection.")

    return rows


def _sql_literal(value: str) -> str:
    """Safely quote a string literal for internally generated SQL."""
    return "'" + value.replace("'", "''") + "'"


def get_order_sales(limit: int = 1000, offset: int = 0) -> list[dict]:
    """
    Return one bounded page of PostgreSQL order-item sales records.

    Revenue comes from order_items.line_total. This function never
    represents the complete dataset unless the caller verifies that
    no subsequent page exists.
    """
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("limit must be an integer.")

    if limit < 1 or limit > 1000:
        raise ValueError("limit must be between 1 and 1000.")

    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")

    query = f"""
        SELECT
            oi.id AS order_item_id,
            o.id AS order_id,
            o.order_number,
            o.order_date,
            o.status AS order_status,
            p.sku,
            p.name AS product_name,
            oi.quantity,
            oi.unit_price,
            oi.discount_amount,
            oi.line_total AS revenue
        FROM public.order_items AS oi
        JOIN public.orders AS o
            ON o.id = oi.order_id
        JOIN public.products AS p
            ON p.id = oi.product_id
        ORDER BY o.order_date DESC, oi.id DESC
        LIMIT {limit}
        OFFSET {offset}
    """
    return _rows_from_query(query)


def get_sales_data(limit: int = 1000, offset: int = 0) -> list[dict]:
    """Deprecated compatibility alias for one bounded order-sales page."""
    return get_order_sales(limit=limit, offset=offset)



def get_sales_by_customer_state(state: str | None = None) -> list[dict]:
    """Aggregate order-item revenue by customer state."""
    query = """
        SELECT
            COALESCE(NULLIF(TRIM(c.state), ''), 'Unknown') AS state,
            COUNT(DISTINCT o.id) AS total_orders,
            SUM(oi.quantity) AS total_units,
            SUM(oi.line_total) AS total_revenue
        FROM public.order_items AS oi
        JOIN public.orders AS o
            ON o.id = oi.order_id
        JOIN public.customers AS c
            ON c.id = o.customer_id
    """

    if state and state.strip():
        query += (
            "\nWHERE LOWER(COALESCE(NULLIF(TRIM(c.state), ''), 'Unknown')) "
            f"= LOWER({_sql_literal(state.strip())})"
        )

    query += """
        GROUP BY COALESCE(NULLIF(TRIM(c.state), ''), 'Unknown')
        ORDER BY total_revenue DESC, state ASC
    """
    return _rows_from_query(query)


def get_sales_by_warehouse_state(state: str | None = None) -> list[dict]:
    """Aggregate order-item revenue by warehouse state."""
    query = """
        SELECT
            COALESCE(NULLIF(TRIM(w.state), ''), 'Unknown') AS state,
            COUNT(DISTINCT o.id) AS total_orders,
            SUM(oi.quantity) AS total_units,
            SUM(oi.line_total) AS total_revenue
        FROM public.order_items AS oi
        JOIN public.orders AS o
            ON o.id = oi.order_id
        JOIN public.warehouses AS w
            ON w.id = o.warehouse_id
    """

    if state and state.strip():
        query += (
            "\nWHERE LOWER(COALESCE(NULLIF(TRIM(w.state), ''), 'Unknown')) "
            f"= LOWER({_sql_literal(state.strip())})"
        )

    query += """
        GROUP BY COALESCE(NULLIF(TRIM(w.state), ''), 'Unknown')
        ORDER BY total_revenue DESC, state ASC
    """
    return _rows_from_query(query)


def get_sales_by_region(region: str | None = None):
    """
    Explicitly reject the retired demo-region interface.

    The PostgreSQL business schema has customer and warehouse states,
    not a generic region column.
    """
    raise ValueError(
        "The region dimension is not present in the PostgreSQL schema. "
        "Use customer-state or warehouse-state sales instead."
    )


def execute_readonly_query(query: str) -> dict:
    """Temporary compatibility alias for the PostgreSQL read-only executor."""
    return execute_business_query(query)
