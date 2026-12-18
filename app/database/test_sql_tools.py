import pytest

import app.tools.sql_tools as sql_tools


SAMPLE_RESULT = {
    "columns": ["state", "total_orders", "total_units", "total_revenue"],
    "rows": [
        {
            "state": "Karnataka",
            "total_orders": 2,
            "total_units": 5,
            "total_revenue": "1250.00",
        }
    ],
    "row_count": 1,
    "status": "ok",
}


def test_get_order_sales_uses_postgresql_business_tables(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return {
            "columns": ["order_item_id", "revenue"],
            "rows": [{"order_item_id": 1, "revenue": "100.00"}],
            "row_count": 1,
            "status": "ok",
        }

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    result = sql_tools.get_order_sales()

    assert result == [{"order_item_id": 1, "revenue": "100.00"}]
    assert "public.order_items" in captured["query"]
    assert "public.orders" in captured["query"]
    assert "public.products" in captured["query"]
    assert "oi.line_total AS revenue" in captured["query"]
    assert "FROM sales" not in captured["query"]


def test_customer_state_sales_uses_customer_state(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return SAMPLE_RESULT

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    result = sql_tools.get_sales_by_customer_state()

    assert result == SAMPLE_RESULT["rows"]
    assert "public.customers AS c" in captured["query"]
    assert "c.state" in captured["query"]
    assert "public.warehouses" not in captured["query"]


def test_customer_state_filter_is_case_insensitive(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return SAMPLE_RESULT

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    sql_tools.get_sales_by_customer_state("karnataka")

    assert "LOWER(" in captured["query"]
    assert "'karnataka'" in captured["query"]


def test_customer_state_filter_escapes_quotes(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return SAMPLE_RESULT

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    sql_tools.get_sales_by_customer_state("O'Brien")

    assert "'O''Brien'" in captured["query"]


def test_warehouse_state_sales_uses_warehouse_state(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return SAMPLE_RESULT

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    result = sql_tools.get_sales_by_warehouse_state()

    assert result == SAMPLE_RESULT["rows"]
    assert "public.warehouses AS w" in captured["query"]
    assert "w.state" in captured["query"]
    assert "public.customers" not in captured["query"]


def test_warehouse_state_filter(monkeypatch):
    captured = {}

    def fake_execute(query):
        captured["query"] = query
        return SAMPLE_RESULT

    monkeypatch.setattr(sql_tools, "execute_business_query", fake_execute)

    sql_tools.get_sales_by_warehouse_state("Tamil Nadu")

    assert "LOWER(" in captured["query"]
    assert "'Tamil Nadu'" in captured["query"]


def test_order_sales_rejects_invalid_executor_result(monkeypatch):
    monkeypatch.setattr(
        sql_tools,
        "execute_business_query",
        lambda query: {"status": "error"},
    )

    with pytest.raises(RuntimeError, match="invalid result"):
        sql_tools.get_order_sales()


def test_legacy_region_interface_fails_explicitly():
    with pytest.raises(ValueError, match="region dimension"):
        sql_tools.get_sales_by_region("South")


def test_legacy_sales_data_alias_uses_order_sales(monkeypatch):
    expected = [{"order_id": 42}]

    monkeypatch.setattr(
        sql_tools,
        "get_order_sales",
        lambda limit=1000, offset=0: expected,
    )

    assert sql_tools.get_sales_data() == expected
