import pytest

import app.tools.sql_tools as sql_tools


def test_readonly_query_delegates_to_postgresql_executor(monkeypatch):
    expected = {
        "columns": ["product_count"],
        "rows": [{"product_count": 80}],
        "row_count": 1,
        "status": "ok",
    }
    captured = {}

    def fake_executor(query):
        captured["query"] = query
        return expected

    monkeypatch.setattr(sql_tools, "_execute_readonly_query", fake_executor)

    result = sql_tools.execute_readonly_query(
        "SELECT COUNT(*) AS product_count FROM public.products"
    )

    assert result == expected
    assert "public.products" in captured["query"]


def test_business_query_delegates_to_postgresql_executor(monkeypatch):
    expected = {
        "columns": ["total_orders"],
        "rows": [{"total_orders": 12}],
        "row_count": 1,
        "status": "ok",
    }
    captured = {}

    def fake_executor(query):
        captured["query"] = query
        return expected

    monkeypatch.setattr(sql_tools, "_execute_readonly_query", fake_executor)

    result = sql_tools.execute_business_query(
        "SELECT COUNT(*) AS total_orders FROM public.orders"
    )

    assert result == expected
    assert "public.orders" in captured["query"]


def test_readonly_executor_errors_are_propagated(monkeypatch):
    def fake_executor(query):
        raise ValueError("Only SELECT queries are allowed")

    monkeypatch.setattr(sql_tools, "_execute_readonly_query", fake_executor)

    with pytest.raises(ValueError, match="Only SELECT"):
        sql_tools.execute_business_query("DELETE FROM public.orders")
