
import pytest

from app.tools.sql_tools import execute_readonly_query


def test_select_query_returns_sales_count():

    query = """
        SELECT COUNT(*) AS total_records
        FROM sales
    """

    result = execute_readonly_query(query)

    assert isinstance(result, list)
    assert result[0]["total_records"] == 10


def test_select_query_returns_product_revenue():

    query = """
        SELECT
            product,
            SUM(quantity * unit_price) AS total_revenue
        FROM sales
        GROUP BY product
        ORDER BY total_revenue DESC
    """

    result = execute_readonly_query(query)

    assert len(result) == 3
    assert result[0]["product"] == "Laptop"
    assert result[0]["total_revenue"] == 1925000


def test_delete_query_is_blocked():

    with pytest.raises(ValueError):
        execute_readonly_query("DELETE FROM sales")


def test_sales_records_remain_unchanged_after_blocked_delete():

    result = execute_readonly_query(
        "SELECT COUNT(*) AS total_records FROM sales"
    )

    assert result[0]["total_records"] == 10
