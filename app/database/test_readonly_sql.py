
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


def test_with_cte_query_is_allowed():
    query = """
        WITH product_totals AS (
            SELECT product, SUM(quantity) AS total_units
            FROM sales
            GROUP BY product
        )
        SELECT COUNT(*) AS product_count
        FROM product_totals
    """

    result = execute_readonly_query(query)

    assert result[0]["product_count"] == 3


def test_query_cannot_read_other_tables():
    with pytest.raises(ValueError):
        execute_readonly_query(
            "SELECT name FROM sqlite_master"
        )


def test_disallowed_sql_function_is_blocked():
    with pytest.raises(ValueError):
        execute_readonly_query(
            "SELECT random() AS value FROM sales"
        )


@pytest.mark.parametrize(
    "query",
    [
        "CREATE TABLE unauthorized_table (id INTEGER)",
        "PRAGMA table_info(sales)",
        "UPDATE sales SET quantity = 0",
        "DROP TABLE sales",
    ],
)
def test_ddl_and_pragma_statements_are_blocked(query):
    with pytest.raises(ValueError):
        execute_readonly_query(query)


def test_query_returning_more_than_1000_rows_is_rejected():
    query = """
        SELECT
            a.id AS first_id,
            b.id AS second_id,
            c.id AS third_id,
            d.id AS fourth_id
        FROM sales AS a
        CROSS JOIN sales AS b
        CROSS JOIN sales AS c
        CROSS JOIN sales AS d
    """

    with pytest.raises(
        ValueError,
        match="more than 1000 records"
    ):
        execute_readonly_query(query)


def test_empty_query_is_rejected():
    with pytest.raises(
        ValueError,
        match="cannot be empty"
    ):
        execute_readonly_query("   ")
