"""
Tests for the PostgreSQL read-only SQL execution layer.

These tests use mocked database connections. No live PostgreSQL
database is required or modified.
"""

import json
from datetime import date, datetime, time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import UUID

import pytest
from sqlglot import exp

from app.database.readonly_sql import (
    ALLOWED_TABLES,
    ALLOWED_SCHEMAS,
    ALLOWED_FUNCTIONS,
    FORBIDDEN_TABLE_PREFIXES,
    ReadOnlySQLError,
    execute_readonly_query,
    validate_sql,
)


# ---------------------------------------------------------------------------
# Pure validation tests (no database connection)
# ---------------------------------------------------------------------------

class TestValidateSqlAccepted:
    """Queries that should pass validation."""

    def test_basic_select(self):
        ast = validate_sql("SELECT * FROM products")
        assert isinstance(ast, exp.Select)

    def test_select_with_where(self):
        ast = validate_sql("SELECT * FROM products WHERE is_active = true")
        assert isinstance(ast, exp.Select)

    def test_select_join(self):
        ast = validate_sql(
            "SELECT p.name, oi.quantity "
            "FROM products p JOIN order_items oi ON p.id = oi.product_id"
        )
        assert isinstance(ast, exp.Select)

    def test_select_aggregation(self):
        ast = validate_sql(
            "SELECT p.name, SUM(oi.quantity * oi.unit_price) AS revenue "
            "FROM products p JOIN order_items oi ON p.id = oi.product_id "
            "GROUP BY p.name"
        )
        assert isinstance(ast, exp.Select)

    def test_select_subquery(self):
        ast = validate_sql(
            "SELECT * FROM orders WHERE order_date > "
            "(SELECT MAX(order_date) FROM orders)"
        )
        assert isinstance(ast, exp.Select)

    def test_aliased_cte_reference(self):
        ast = validate_sql(
            "WITH product_totals AS ("
            "  SELECT product_id, SUM(quantity) AS total_quantity "
            "  FROM order_items GROUP BY product_id"
            ") "
            "SELECT pt.product_id, pt.total_quantity "
            "FROM product_totals AS pt"
        )
        assert isinstance(ast, exp.Select)

    def test_nested_cte_with_authorized_table(self):
        ast = validate_sql(
            "WITH outer_cte AS ("
            "  WITH inner_cte AS ("
            "    SELECT id FROM products"
            "  ) "
            "  SELECT id FROM inner_cte"
            ") "
            "SELECT id FROM outer_cte"
        )
        assert isinstance(ast, exp.Select)

    def test_nested_cte_with_unauthorized_table(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "WITH outer_cte AS ("
                "  WITH inner_cte AS ("
                "    SELECT id FROM checkpoints"
                "  ) "
                "  SELECT id FROM inner_cte"
                ") "
                "SELECT id FROM outer_cte"
            )

    def test_select_with_cte(self):
        ast = validate_sql(
            "WITH totals AS ("
            "  SELECT product_id, SUM(quantity) AS qty "
            "  FROM order_items GROUP BY product_id"
            ") SELECT * FROM totals"
        )
        assert isinstance(ast, exp.Select)

    def test_select_with_recursive_cte(self):
        ast = validate_sql(
            "WITH RECURSIVE t(n) AS ("
            "  SELECT 1 UNION ALL SELECT n + 1 FROM t WHERE n < 10"
            ") SELECT * FROM t"
        )
        assert isinstance(ast, exp.Select)

    def test_select_quoted_identifiers(self):
        ast = validate_sql('SELECT "product_name" FROM "products"')
        assert isinstance(ast, exp.Select)

    def test_select_dollar_quoted_string_with_semicolon(self):
        ast = validate_sql("SELECT $$test; semicolon$$ AS x")
        assert isinstance(ast, exp.Select)

    def test_select_escaped_string_literals(self):
        ast = validate_sql("SELECT 'it''s a test' AS x")
        assert isinstance(ast, exp.Select)

    def test_select_nested_comments(self):
        ast = validate_sql("SELECT /* outer /* inner */ comment */ 1 AS x")
        assert isinstance(ast, exp.Select)

    def test_select_with_having(self):
        ast = validate_sql(
            "SELECT p.name, SUM(oi.quantity) AS total_qty "
            "FROM products p JOIN order_items oi ON p.id = oi.product_id "
            "GROUP BY p.name HAVING SUM(oi.quantity) > 100"
        )
        assert isinstance(ast, exp.Select)

    def test_select_with_order_by_and_limit(self):
        ast = validate_sql(
            "SELECT * FROM products ORDER BY list_price DESC LIMIT 10"
        )
        assert isinstance(ast, exp.Select)

    def test_select_union(self):
        ast = validate_sql(
            "SELECT id, name FROM products "
            "UNION "
            "SELECT id, name FROM products"
        )
        assert isinstance(ast, exp.Union)

    def test_select_union_all(self):
        ast = validate_sql(
            "SELECT id, name FROM products "
            "UNION ALL "
            "SELECT id, name FROM products"
        )
        assert isinstance(ast, exp.Union)

    def test_select_union_with_where(self):
        ast = validate_sql(
            "SELECT * FROM products WHERE is_active = true "
            "UNION ALL "
            "SELECT * FROM products WHERE is_active = false"
        )
        assert isinstance(ast, exp.Union)

    def test_select_union_nested(self):
        ast = validate_sql(
            "(SELECT * FROM products WHERE is_active = true) "
            "UNION ALL "
            "(SELECT * FROM products WHERE is_active = false)"
        )
        assert isinstance(ast, exp.Union)

    def test_select_union_with_subquery_branch(self):
        ast = validate_sql(
            "SELECT * FROM products "
            "UNION ALL "
            "SELECT * FROM (SELECT * FROM orders WHERE total_amount > 0) AS sub"
        )
        assert isinstance(ast, exp.Union)


class TestValidateSqlRejected:
    """Queries that should be rejected."""

    def test_empty_query(self):
        with pytest.raises(ReadOnlySQLError, match="cannot be empty"):
            validate_sql("")

    def test_whitespace_only_query(self):
        with pytest.raises(ReadOnlySQLError, match="cannot be empty"):
            validate_sql("   ")

    def test_multiple_statements(self):
        with pytest.raises(ReadOnlySQLError, match="Multiple SQL statements"):
            validate_sql("SELECT * FROM products; DELETE FROM products")

    def test_insert_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("INSERT INTO products (name) VALUES ('x')")

    def test_update_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("UPDATE products SET name = 'x'")

    def test_delete_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("DELETE FROM products")

    def test_drop_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("DROP TABLE products")

    def test_alter_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("ALTER TABLE products ADD COLUMN x INT")

    def test_create_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("CREATE TABLE x (id INT)")

    def test_truncate_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("TRUNCATE TABLE products")

    def test_data_modifying_cte(self):
        with pytest.raises(ReadOnlySQLError, match="Data-modifying CTEs"):
            validate_sql(
                "WITH del AS (DELETE FROM products RETURNING *) "
                "SELECT * FROM del"
            )

    def test_multiple_ctes_with_dml_in_later_cte(self):
        with pytest.raises(ReadOnlySQLError, match="Data-modifying CTEs"):
            validate_sql(
                "WITH a AS (SELECT 1 AS x), "
                "b AS (DELETE FROM products RETURNING *) "
                "SELECT * FROM a"
            )

    def test_nested_data_modifying_cte(self):
        with pytest.raises(ReadOnlySQLError, match="Data-modifying CTEs"):
            validate_sql(
                "WITH outer_cte AS ("
                "  WITH inner_del AS (DELETE FROM products RETURNING *) "
                "  SELECT * FROM inner_del"
                ") SELECT * FROM outer_cte"
            )

    def test_select_into_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="SELECT INTO"):
            validate_sql("SELECT * INTO new_table FROM products")

    def test_select_for_update_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Row-locking"):
            validate_sql("SELECT * FROM products FOR UPDATE")

    def test_select_for_share_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Row-locking"):
            validate_sql("SELECT * FROM products FOR SHARE")

    def test_nested_select_into_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="SELECT INTO"):
            validate_sql(
                "SELECT * FROM (SELECT * INTO new_table FROM products) AS sub"
            )

    def test_nested_for_update_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Row-locking"):
            validate_sql(
                "SELECT * FROM (SELECT * FROM products FOR UPDATE) AS sub"
            )

    def test_nested_for_share_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Row-locking"):
            validate_sql(
                "SELECT * FROM (SELECT * FROM products FOR SHARE) AS sub"
            )

    def test_union_branch_select_into_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="SELECT INTO"):
            validate_sql(
                "SELECT * FROM products "
                "UNION ALL "
                "SELECT * INTO new_table FROM products"
            )

    def test_union_branch_for_update_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Row-locking"):
            validate_sql(
                "SELECT * FROM products "
                "UNION ALL "
                "SELECT * FROM products FOR UPDATE"
            )

    def test_unauthorized_table(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM nonexistent_table")

    def test_unauthorized_schema(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM private_schema.products")

    def test_information_schema_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM information_schema.tables")

    def test_pg_catalog_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM pg_catalog.pg_tables")

    def test_alembic_version_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM alembic_version")

    def test_checkpoint_table_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM checkpoints")

    def test_langgraph_checkpoint_table_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM langgraph_checkpoints")

    def test_dangerous_function_pg_sleep(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT pg_sleep(1) FROM products")

    def test_unknown_function_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT some_unknown_function() FROM products")

    def test_table_bypass_via_alias(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM nonexistent_table AS nt")

    def test_table_bypass_via_subquery(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT * FROM (SELECT * FROM nonexistent_table) AS sub")

    def test_cte_name_collides_with_business_table(self):
        """CTE named 'products' must not bypass allowlist for real table."""
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "WITH products AS (SELECT * FROM nonexistent_table) "
                "SELECT * FROM products, nonexistent_table"
            )

    def test_cte_name_collides_with_unauthorized_table(self):
        """CTE named 'checkpoints' must not bypass forbidden prefix."""
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "WITH checkpoints AS (SELECT 1 AS x) "
                "SELECT * FROM checkpoints, nonexistent_table"
            )

    def test_schema_qualified_cte_name_still_validated(self):
        """Schema-qualified reference must be rejected even if table name matches CTE."""
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "WITH products AS (SELECT 1 AS x) "
                "SELECT * FROM private_schema.products"
            )

    def test_cte_name_does_not_bypass_public_table_allowlist(self):
        """A qualified physical table must not be mistaken for a CTE."""
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "WITH checkpoints AS (SELECT 1 AS id) "
                "SELECT * FROM public.checkpoints"
            )

    def test_grant_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("GRANT SELECT ON products TO public")

    def test_revoke_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="Only SELECT"):
            validate_sql("REVOKE SELECT ON products FROM public")

    def test_union_with_unauthorized_table(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "SELECT * FROM products "
                "UNION ALL "
                "SELECT * FROM nonexistent_table"
            )

    def test_union_with_dangerous_function(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql(
                "SELECT * FROM products "
                "UNION ALL "
                "SELECT pg_sleep(1) FROM products"
            )

    def test_union_with_data_modifying_cte(self):
        with pytest.raises(ReadOnlySQLError, match="Data-modifying CTEs"):
            validate_sql(
                "WITH del AS (DELETE FROM products RETURNING *) "
                "SELECT * FROM del "
                "UNION ALL "
                "SELECT * FROM products"
            )

    def test_union_with_select_into(self):
        with pytest.raises(ReadOnlySQLError, match="SELECT INTO"):
            validate_sql(
                "SELECT * FROM products "
                "UNION ALL "
                "SELECT * INTO new_table FROM products"
            )

    def test_malformed_sql(self):
        with pytest.raises(ReadOnlySQLError, match="Invalid SQL syntax"):
            validate_sql("SELECT * FROM products WHERE")

    def test_malformed_sql_unclosed_quote(self):
        with pytest.raises(ReadOnlySQLError, match="Invalid SQL syntax"):
            validate_sql("SELECT * FROM products WHERE name = 'unclosed")


class TestValidateSqlFunctionAllowlist:
    """Tests for the function allowlist."""

    def test_allowed_aggregate_functions(self):
        for func in ["COUNT", "SUM", "AVG", "MIN", "MAX"]:
            ast = validate_sql(f"SELECT {func}(quantity) FROM order_items")
            assert isinstance(ast, exp.Select)

    def test_allowed_scalar_functions(self):
        for func in ["LOWER", "UPPER", "TRIM", "ROUND", "COALESCE"]:
            ast = validate_sql(f"SELECT {func}(name) FROM products")
            assert isinstance(ast, exp.Select)

    def test_allowed_date_functions(self):
        ast = validate_sql("SELECT DATE_TRUNC('month', order_date) FROM orders")
        assert isinstance(ast, exp.Select)

    def test_allowed_cast(self):
        ast = validate_sql("SELECT CAST(quantity AS TEXT) FROM order_items")
        assert isinstance(ast, exp.Select)

    def test_allowed_current_date(self):
        ast = validate_sql("SELECT CURRENT_DATE FROM orders")
        assert isinstance(ast, exp.Select)

    def test_allowed_current_timestamp(self):
        ast = validate_sql("SELECT CURRENT_TIMESTAMP FROM orders")
        assert isinstance(ast, exp.Select)

    def test_allowed_now(self):
        ast = validate_sql("SELECT NOW() FROM orders")
        assert isinstance(ast, exp.Select)

    def test_allowed_date_part(self):
        ast = validate_sql("SELECT DATE_PART('year', order_date) FROM orders")
        assert isinstance(ast, exp.Select)

    def test_allowed_greatest_least(self):
        ast = validate_sql("SELECT GREATEST(1, 2), LEAST(1, 2) FROM products")
        assert isinstance(ast, exp.Select)

    def test_unknown_function_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT some_unknown_function() FROM products")

    def test_dangerous_function_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT pg_sleep(1) FROM products")

    def test_dangerous_function_set_config_rejected(self):
        with pytest.raises(ReadOnlySQLError, match="not allowed"):
            validate_sql("SELECT set_config('a', 'b', true) FROM products")


# ---------------------------------------------------------------------------
# Execution tests (mocked database connection)
# ---------------------------------------------------------------------------

class TestExecuteReadonlyQuery:
    """Tests for execute_readonly_query with mocked connections."""

    def _make_mock_connection(self, rows, columns):
        """Create a mock SQLAlchemy connection."""
        mock_result = Mock()
        mock_result.keys.return_value = columns
        mock_result.fetchmany.return_value = [tuple(row) for row in rows]

        mock_connection = Mock()
        mock_connection.execute.return_value = mock_result
        mock_connection.close = Mock()
        mock_connection.rollback = Mock()
        return mock_connection

    def test_successful_query_returns_structured_result(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = self._make_mock_connection(
                rows=[(1, "Laptop", 85000)],
                columns=["id", "name", "list_price"],
            )
            mock_get_conn.return_value = mock_conn

            result = execute_readonly_query(
                "SELECT id, name, list_price FROM products WHERE id = 1"
            )

            assert result["status"] == "ok"
            assert result["columns"] == ["id", "name", "list_price"]
            assert result["row_count"] == 1
            assert result["rows"] == [{"id": 1, "name": "Laptop", "list_price": 85000}]
            mock_conn.close.assert_called_once()

    def test_empty_result_set(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = self._make_mock_connection(
                rows=[], columns=["id", "name"]
            )
            mock_get_conn.return_value = mock_conn

            result = execute_readonly_query(
                "SELECT id, name FROM products WHERE id = -1"
            )

            assert result["status"] == "ok"
            assert result["row_count"] == 0
            assert result["rows"] == []

    def test_more_than_1000_rows_rejected(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = self._make_mock_connection(
                rows=[(i,) for i in range(1001)],
                columns=["id"],
            )
            mock_get_conn.return_value = mock_conn

            with pytest.raises(ReadOnlySQLError, match="more than 1000"):
                execute_readonly_query("SELECT id FROM products")

            mock_conn.close.assert_called_once()

    def test_database_error_sanitized(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = Mock()
            mock_conn.execute.side_effect = Exception(
                "Sensitive database error: password=secret"
            )
            mock_conn.close = Mock()
            mock_conn.rollback = Mock()
            mock_get_conn.return_value = mock_conn

            with pytest.raises(ReadOnlySQLError) as exc_info:
                execute_readonly_query("SELECT * FROM products")

            error_text = str(exc_info.value)
            assert "Sensitive database error" not in error_text
            assert "password=secret" not in error_text
            assert "SQL execution failed" in error_text
            mock_conn.close.assert_called_once()
            mock_conn.rollback.assert_called_once()

    def test_connection_acquisition_error_sanitized(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_get_conn.side_effect = Exception(
                "Connection failed: password=super-secret"
            )

            with pytest.raises(ReadOnlySQLError) as exc_info:
                execute_readonly_query("SELECT * FROM products")

            error_text = str(exc_info.value)
            assert error_text == "SQL execution failed."
            assert "super-secret" not in error_text
            assert "password" not in error_text
            mock_get_conn.assert_called_once()

    def test_connection_closes_after_exception(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = Mock()
            mock_conn.execute.side_effect = Exception("Connection lost")
            mock_conn.close = Mock()
            mock_conn.rollback = Mock()
            mock_get_conn.return_value = mock_conn

            with pytest.raises(ReadOnlySQLError):
                execute_readonly_query("SELECT * FROM products")

            mock_conn.close.assert_called_once()
            mock_conn.rollback.assert_called_once()

    def test_readonly_transaction_set_before_execution(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = self._make_mock_connection(
                rows=[(1,)], columns=["id"]
            )
            mock_get_conn.return_value = mock_conn

            execute_readonly_query("SELECT id FROM products WHERE id = 1")

            # Verify SET TRANSACTION READ ONLY was called before the query
            execute_calls = mock_conn.execute.call_args_list
            assert len(execute_calls) == 2
            first_call_sql = str(execute_calls[0][0][0])
            assert "SET TRANSACTION READ ONLY" in first_call_sql
            second_call_sql = str(execute_calls[1][0][0])
            assert "SELECT id FROM products" in second_call_sql

    def test_rollback_on_execution_failure(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = Mock()
            mock_conn.execute.side_effect = Exception("Query failed")
            mock_conn.close = Mock()
            mock_conn.rollback = Mock()
            mock_get_conn.return_value = mock_conn

            with pytest.raises(ReadOnlySQLError):
                execute_readonly_query("SELECT * FROM products")

            mock_conn.rollback.assert_called_once()
            mock_conn.close.assert_called_once()

    def test_validation_error_does_not_connect(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            with pytest.raises(ReadOnlySQLError):
                execute_readonly_query("DELETE FROM products")

            mock_get_conn.assert_not_called()

    def test_validation_error_does_not_connect_empty(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            with pytest.raises(ReadOnlySQLError):
                execute_readonly_query("")

            mock_get_conn.assert_not_called()

    def test_credentials_not_in_error(self):
        with patch(
            "app.database.readonly_sql.get_readonly_postgres_connection"
        ) as mock_get_conn:
            mock_conn = Mock()
            mock_conn.execute.side_effect = Exception(
                "connection failed for user orchestrai_app with password secret123"
            )
            mock_conn.close = Mock()
            mock_conn.rollback = Mock()
            mock_get_conn.return_value = mock_conn

            with pytest.raises(ReadOnlySQLError) as exc_info:
                execute_readonly_query("SELECT * FROM products")

            error_text = str(exc_info.value)
            assert "orchestrai_app" not in error_text
            assert "secret123" not in error_text
            mock_conn.close.assert_called_once()
            mock_conn.rollback.assert_called_once()


# ---------------------------------------------------------------------------
# Result serialization tests
# ---------------------------------------------------------------------------

class TestResultSerialization:
    """Tests for value serialization in query results."""

    def test_decimal_preserved(self):
        from app.database.readonly_sql import _serialize_value
        val = Decimal("1925000.00")
        result = _serialize_value(val)
        assert result == "1925000.00"
        assert isinstance(result, str)

    def test_decimal_json_serializable(self):
        from app.database.readonly_sql import _serialize_value
        import json
        val = Decimal("1925000.00")
        result = _serialize_value(val)
        # Must be JSON-serializable without float conversion
        serialized = json.dumps(result)
        assert serialized == '"1925000.00"'
        assert json.loads(serialized) == "1925000.00"

    def test_execution_result_json_serializable(self):
        from app.database.readonly_sql import _serialize_value
        import json
        val = Decimal("1925000.00")
        result = _serialize_value(val)
        # Complete execution result must be JSON-serializable
        execution_result = {
            "columns": ["revenue"],
            "rows": [{"revenue": result}],
            "row_count": 1,
            "status": "ok",
        }
        serialized = json.dumps(execution_result)
        assert "1925000.00" in serialized

    def test_none_serialized(self):
        from app.database.readonly_sql import _serialize_value
        assert _serialize_value(None) is None

    def test_uuid_serialized(self):
        from app.database.readonly_sql import _serialize_value
        val = UUID("550e8400-e29b-41d4-a716-446655440000")
        result = _serialize_value(val)
        assert result == "550e8400-e29b-41d4-a716-446655440000"
        assert isinstance(result, str)

    def test_datetime_serialized(self):
        from app.database.readonly_sql import _serialize_value
        val = datetime(2026, 12, 17, 13, 0, 0)
        result = _serialize_value(val)
        assert result == "2026-12-17T13:00:00"
        assert isinstance(result, str)

    def test_date_serialized(self):
        from app.database.readonly_sql import _serialize_value
        val = date(2026, 12, 17)
        result = _serialize_value(val)
        assert result == "2026-12-17"
        assert isinstance(result, str)

    def test_time_serialized(self):
        from app.database.readonly_sql import _serialize_value
        val = time(13, 0, 0)
        result = _serialize_value(val)
        assert result == "13:00:00"
        assert isinstance(result, str)

    def test_standard_values_unchanged(self):
        from app.database.readonly_sql import _serialize_value
        assert _serialize_value(42) == 42
        assert _serialize_value("hello") == "hello"
        assert _serialize_value(3.14) == 3.14
        assert _serialize_value(True) is True


# ---------------------------------------------------------------------------
# Allowlist integrity tests
# ---------------------------------------------------------------------------

class TestAllowlistIntegrity:
    """Tests that the allowlists are properly defined."""

    def test_allowed_tables_is_explicit(self):
        expected = {
            "customers", "categories", "suppliers", "products",
            "warehouses", "campaigns", "orders", "order_items",
            "payments", "shipments", "returns", "return_items",
            "inventory_movements", "inventory_balances",
        }
        assert ALLOWED_TABLES == expected

    def test_allowed_schemas_is_public_only(self):
        assert ALLOWED_SCHEMAS == {"public"}

    def test_allowed_functions_is_conservative(self):
        assert "COUNT" in ALLOWED_FUNCTIONS
        assert "SUM" in ALLOWED_FUNCTIONS
        assert "pg_sleep" not in ALLOWED_FUNCTIONS
        assert "set_config" not in ALLOWED_FUNCTIONS

    def test_forbidden_prefixes_include_checkpoints(self):
        assert "checkpoints" in FORBIDDEN_TABLE_PREFIXES
        assert "checkpoint_" in FORBIDDEN_TABLE_PREFIXES
        assert "langgraph_" in FORBIDDEN_TABLE_PREFIXES
        assert "alembic" in FORBIDDEN_TABLE_PREFIXES
