"""
PostgreSQL read-only SQL execution layer for ORCHESTRAI.

Provides secure execution of AI-generated SQL queries against the
dedicated read-only PostgreSQL role. All queries are validated using
SQLGlot's PostgreSQL-aware parser before execution.

Security model:
- Database-level: the orchestrai_readonly role enforces
  default_transaction_read_only = on and statement_timeout = 15s.
- Application-level: SQLGlot-based AST validation rejects non-SELECT
  statements, data-modifying CTEs, unauthorized tables/schemas,
  system catalogs, dangerous functions, and row-locking clauses.
- Application-level: explicit SET TRANSACTION READ ONLY before each
  query execution, with rollback on failure.
"""

import logging
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlglot import exp, parse
from sqlglot.optimizer.scope import Scope, traverse_scope
from sqlglot.errors import ErrorLevel, ParseError, TokenError

from app.database.db import get_readonly_postgres_connection

logger = logging.getLogger(__name__)

MAX_ROWS = 1000

# Explicit allowlist of business tables in the public schema.
# Only these tables may be referenced in AI-generated queries.
ALLOWED_TABLES = {
    "customers",
    "categories",
    "suppliers",
    "products",
    "warehouses",
    "campaigns",
    "orders",
    "order_items",
    "payments",
    "shipments",
    "returns",
    "return_items",
    "inventory_movements",
    "inventory_balances",
}

# Only the public schema is permitted.
ALLOWED_SCHEMAS = {"public"}

# Schemas that must never be accessed.
FORBIDDEN_SCHEMAS = {
    "pg_catalog",
    "information_schema",
    "pg_toast",
}

# Table name prefixes that are never allowed.
FORBIDDEN_TABLE_PREFIXES = (
    "checkpoints",
    "checkpoint_",
    "langgraph_",
    "alembic",
)

# Conservative function allowlist for AI-generated queries.
# Only explicitly reviewed functions are permitted.
ALLOWED_FUNCTIONS = {
    # Standard aggregates
    "COUNT",
    "SUM",
    "AVG",
    "MIN",
    "MAX",
    # Safe scalar functions
    "COALESCE",
    "NULLIF",
    "ABS",
    "ROUND",
    "CEIL",
    "FLOOR",
    "LOWER",
    "UPPER",
    "LENGTH",
    "TRIM",
    "SUBSTRING",
    "POSITION",
    "EXTRACT",
    "DATE_PART",
    "DATE_TRUNC",
    "TIMESTAMP_TRUNC",
    "NOW",
    "CURRENT_DATE",
    "CURRENT_TIMESTAMP",
    # Comparison / logic
    "GREATEST",
    "LEAST",
    # Type casting
    "CAST",
}


class ReadOnlySQLError(ValueError):
    """Raised when a SQL query fails read-only validation or execution."""


def _get_table_references(ast: exp.Expression) -> list[exp.Table]:
    """Extract all table references from a parsed SQL AST.

    Excludes tables that appear in SELECT INTO destination clauses,
    since those are write targets, not source tables.
    """
    all_tables = list(ast.find_all(exp.Table))
    source_tables = []
    for table in all_tables:
        # Walk up the parent chain to check if this table is inside
        # an exp.Into node (i.e., it's a destination table, not a source).
        parent = table.parent
        is_into_target = False
        while parent is not None:
            if isinstance(parent, exp.Into):
                is_into_target = True
                break
            parent = parent.parent
        if not is_into_target:
            source_tables.append(table)
    return source_tables


def _get_function_calls(ast: exp.Expression) -> list[exp.Func]:
    """Extract all function calls from a parsed SQL AST."""
    return list(ast.find_all(exp.Func))


def _get_cte_names(ast: exp.Expression) -> set[str]:
    """Extract CTE names so they are not mistaken for physical tables."""
    return {cte.alias_or_name.lower() for cte in ast.find_all(exp.CTE) if cte.alias_or_name}


def _validate_table_references(ast: exp.Expression) -> None:
    """Validate physical table references using SQLGlot's scope analysis.

    An unqualified table reference is treated as a CTE only when SQLGlot
    resolves that reference to a Scope in the current query scope.

    Qualified references are always treated as physical database objects.
    This prevents a CTE name from bypassing schema or table allowlists.
    """
    for scope in traverse_scope(ast):
        for table in scope.tables:
            catalog = table.catalog
            if catalog and catalog.strip():
                raise ReadOnlySQLError(
                    "Cross-catalog table references are not allowed."
                )

            schema = table.db
            if schema and schema.strip():
                schema_lower = schema.lower()
                if schema_lower not in ALLOWED_SCHEMAS:
                    raise ReadOnlySQLError(
                        f"Access to schema '{schema}' is not allowed."
                    )

            # Only an unqualified reference resolved to a CTE Scope
            # may bypass physical table allowlist validation.
            source_name = table.alias_or_name
            source = scope.sources.get(source_name)

            if not schema and isinstance(source, Scope):
                continue

            table_name = table.name.lower()

            for prefix in FORBIDDEN_TABLE_PREFIXES:
                if table_name.startswith(prefix):
                    raise ReadOnlySQLError(
                        f"Access to table '{table_name}' is not allowed."
                    )

            if table_name in FORBIDDEN_SCHEMAS:
                raise ReadOnlySQLError(
                    f"Access to system catalog '{table_name}' is not allowed."
                )

            if table_name not in ALLOWED_TABLES:
                raise ReadOnlySQLError(
                    f"Access to table '{table_name}' is not allowed."
                )

def _validate_function_calls(functions: list[exp.Func]) -> None:
    """Fail closed unless every function is explicitly allowlisted.

    SQLGlot normalizes PostgreSQL functions into AST classes. For known
    AST classes, sql_name() provides the normalized SQL function name.
    Anonymous functions retain their original name and are checked
    separately.
    """
    for func in functions:
        # CASE is a safe SQL conditional expression, not a function call.
        if isinstance(func, (exp.Case, exp.If)):
            continue

        if isinstance(func, exp.Anonymous):
            func_name = func.name
        else:
            func_name = func.sql_name()

        if not func_name:
            raise ReadOnlySQLError(
                "Unrecognized function call in read-only query."
            )

        normalized_name = func_name.upper()

        if normalized_name not in ALLOWED_FUNCTIONS:
            raise ReadOnlySQLError(
                f"Function '{func_name}' is not allowed in read-only queries."
            )

def _validate_no_data_modifying_ctes(ast: exp.Expression) -> None:
    """Reject any CTE that contains data-modifying statements."""
    for cte in ast.find_all(exp.CTE):
        cte_query = cte.this
        if cte_query is None:
            continue
        for node in cte_query.walk():
            if isinstance(node, (exp.Insert, exp.Update, exp.Delete, exp.Merge)):
                raise ReadOnlySQLError(
                    "Data-modifying CTEs are not allowed."
                )


def _validate_no_row_locks(ast: exp.Expression) -> None:
    """Reject row-locking clauses such as FOR UPDATE and FOR SHARE."""
    locks = ast.args.get("locks")
    if locks:
        raise ReadOnlySQLError(
            "Row-locking clauses are not allowed in read-only queries."
        )


def _validate_no_select_into(ast: exp.Expression) -> None:
    """Reject SELECT INTO."""
    into = ast.args.get("into")
    if into is not None:
        raise ReadOnlySQLError("SELECT INTO is not allowed.")


def _validate_select_node(node: exp.Expression) -> None:
    """Validate restrictions that apply to an individual SELECT node."""
    _validate_no_select_into(node)
    _validate_no_row_locks(node)
    _validate_no_data_modifying_ctes(node)

def _validate_select_tree(ast: exp.Expression) -> None:
    """Validate every SELECT node and every physical table/function reference.

    SQLGlot's AST traversal includes nested SELECTs and UNION branches.
    Scope-aware table resolution distinguishes CTE references from
    physical database tables without using a global CTE-name set.
    """
    for select_node in ast.find_all(exp.Select):
        _validate_select_node(select_node)

    _validate_table_references(ast)
    _validate_function_calls(_get_function_calls(ast))

def validate_sql(sql: str) -> exp.Expression:
    """
    Validate a SQL query using SQLGlot's PostgreSQL parser and AST analysis.

    Supports SELECT and UNION/UNION ALL. Both branches of a UNION are
    validated independently.

    Returns the parsed AST if valid.

    Raises:
        ReadOnlySQLError: If the query fails validation.
    """
    if not sql or not sql.strip():
        raise ReadOnlySQLError("SQL query cannot be empty.")

    # Parse all statements. parse() returns a list; parse_one() silently
    # drops subsequent statements, which is unsafe for security validation.
    try:
        statements = parse(sql, read="postgres", error_level=ErrorLevel.IMMEDIATE)
    except (ParseError, TokenError, Exception) as error:
        # Sanitize all parser exceptions — never expose raw SQL, parser
        # internals, or chained tracebacks to the caller.
        raise ReadOnlySQLError("Invalid SQL syntax.") from None

    if len(statements) == 0:
        raise ReadOnlySQLError("SQL query cannot be empty.")

    if len(statements) > 1:
        raise ReadOnlySQLError("Multiple SQL statements are not allowed.")

    statement = statements[0]

    # Only SELECT or UNION statements are allowed.
    if isinstance(statement, exp.Union):
        # Collect CTE names from the entire Union AST.
        # Reject data-modifying CTEs anywhere in the Union AST.
        _validate_no_data_modifying_ctes(statement)
        # Validate every leaf SELECT node in the Union tree.
        _validate_select_tree(statement)
    elif isinstance(statement, exp.Select):
        _validate_select_tree(statement)
    else:
        raise ReadOnlySQLError(
            "Only SELECT queries are allowed."
        )

    return statement


def _serialize_value(value: Any) -> Any:
    """Serialize a database value to a JSON-compatible Python type.

    Preserves numeric accuracy for Decimal values (no float conversion).
    """
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)  # Preserve exact decimal representation
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    return value


def execute_readonly_query(query: str) -> dict[str, Any]:
    """
    Execute a read-only SQL query against PostgreSQL using the dedicated
    read-only role.

    Returns a structured result dict with columns, rows, row_count, and status.

    Raises:
        ReadOnlySQLError: If validation fails or execution errors occur.
    """
    # Validate before connecting.
    validate_sql(query)

    connection = None

    try:
        # Connection acquisition is inside the protected block so connection
        # failures are sanitized consistently with execution failures.
        connection = get_readonly_postgres_connection()

        from sqlalchemy import text

        # Explicit read-only transaction enforcement before query execution.
        # This complements the database role's default_transaction_read_only.
        connection.execute(text("SET TRANSACTION READ ONLY"))

        result = connection.execute(text(query))

        columns = list(result.keys()) if result.keys() else []

        rows = result.fetchmany(MAX_ROWS + 1)
        if len(rows) > MAX_ROWS:
            raise ReadOnlySQLError(
                f"Query returned more than {MAX_ROWS} records."
            )

        row_data = [
            {col: _serialize_value(val) for col, val in zip(columns, row)}
            for row in rows
        ]

        return {
            "columns": columns,
            "rows": row_data,
            "row_count": len(row_data),
            "status": "ok",
        }

    except ReadOnlySQLError:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass
        raise

    except Exception as error:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass

        logger.error(
            "Read-only SQL execution failed | error_type=%s",
            type(error).__name__,
        )
        raise ReadOnlySQLError("SQL execution failed.") from None

    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.warning(
                    "Read-only SQL connection cleanup failed."
                )
