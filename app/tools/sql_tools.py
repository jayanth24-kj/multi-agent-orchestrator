from app.database.db import get_connection


def get_sales_data():

    connection = get_connection()
    cursor = connection.cursor()

    try:
        cursor.execute("""
            SELECT
                id,
                product,
                region,
                quantity,
                unit_price,
                sale_date,
                (quantity * unit_price) AS revenue
            FROM sales
            ORDER BY sale_date DESC
        """)

        records = cursor.fetchall()

        return [dict(record) for record in records]

    finally:
        connection.close()


def get_sales_by_region(region: str | None = None):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        query = """
            SELECT
                region,
                SUM(quantity) AS total_units,
                SUM(quantity * unit_price) AS total_revenue
            FROM sales
        """
        parameters = ()

        if region:
            query += " WHERE LOWER(region) = LOWER(?)"
            parameters = (region.strip(),)

        query += """
            GROUP BY region
            ORDER BY total_revenue DESC
        """

        cursor.execute(query, parameters)

        records = cursor.fetchall()

        return [dict(record) for record in records]

    finally:
        connection.close()

import sqlite3


def execute_readonly_query(query: str):

    query = query.strip()

    if not query:
        raise ValueError("SQL query cannot be empty")

    normalized_query = query.upper()

    if not (
        normalized_query.startswith("SELECT")
        or normalized_query.startswith("WITH")
    ):
        raise ValueError("Only SELECT queries are allowed")

    connection = get_connection()

    try:
        connection.execute("PRAGMA query_only = ON")

        allowed_actions = {
            sqlite3.SQLITE_SELECT,
            sqlite3.SQLITE_READ,
            sqlite3.SQLITE_FUNCTION,
        }

        if hasattr(sqlite3, "SQLITE_RECURSIVE"):
            allowed_actions.add(sqlite3.SQLITE_RECURSIVE)

        allowed_functions = {
            "COUNT", "SUM", "AVG", "MIN", "MAX",
            "ROUND", "LOWER", "UPPER", "LENGTH",
        }

        def authorize(action, arg1, arg2, database, trigger):

            if action not in allowed_actions:
                return sqlite3.SQLITE_DENY

            if action == sqlite3.SQLITE_READ:
                # Persistent database reads are restricted to sales.
                # database=None represents transient CTE result reads.
                if database == "main":
                    if arg1 != "sales":
                        return sqlite3.SQLITE_DENY
                elif database is not None:
                    return sqlite3.SQLITE_DENY

            if action == sqlite3.SQLITE_FUNCTION:
                function_name = (arg2 or arg1 or "").upper()

                if function_name not in allowed_functions:
                    return sqlite3.SQLITE_DENY

            return sqlite3.SQLITE_OK

        connection.set_authorizer(authorize)

        cursor = connection.cursor()
        cursor.execute(query)

        records = cursor.fetchmany(1001)

        if len(records) > 1000:
            raise ValueError("Query returned more than 1000 records")

        columns = [column[0] for column in cursor.description or []]

        return [
            dict(zip(columns, record))
            for record in records
        ]

    except sqlite3.Error as error:
        raise ValueError(f"SQL execution failed: {error}")

    finally:
        connection.close()
