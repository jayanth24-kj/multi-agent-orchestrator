
from app.database.db import get_connection


def get_sales_summary(
    start_date=None,
    end_date=None,
    product=None,
    region=None
):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Build one shared filter for all analytics queries.
        conditions = []
        params = []

        if start_date:
            conditions.append("sale_date >= ?")
            params.append(start_date)

        if end_date:
            conditions.append("sale_date <= ?")
            params.append(end_date)

        if product:
            conditions.append("product = ?")
            params.append(product)

        if region:
            conditions.append("region = ?")
            params.append(region)

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions else ""
        )

        # 1. Overall sales performance
        cursor.execute(
            f"""
            SELECT
                COUNT(*) AS total_transactions,
                COALESCE(SUM(quantity), 0) AS total_units_sold,
                COALESCE(SUM(quantity * unit_price), 0) AS total_revenue
            FROM sales
            {where_clause}
            """,
            params
        )

        overall = dict(cursor.fetchone())

        # 2. Product-wise performance
        cursor.execute(
            f"""
            SELECT
                product,
                SUM(quantity) AS units_sold,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            {where_clause}
            GROUP BY product
            ORDER BY revenue DESC
            """,
            params
        )

        product_performance = [
            dict(row) for row in cursor.fetchall()
        ]

        # 3. Region-wise performance
        cursor.execute(
            f"""
            SELECT
                region,
                SUM(quantity) AS units_sold,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            {where_clause}
            GROUP BY region
            ORDER BY revenue DESC
            """,
            params
        )

        region_performance = [
            dict(row) for row in cursor.fetchall()
        ]

        # 4. Monthly sales performance
        cursor.execute(
            f"""
            SELECT
                strftime('%Y-%m', sale_date) AS month,
                SUM(quantity) AS units_sold,
                SUM(quantity * unit_price) AS revenue,
                COUNT(*) AS total_transactions
            FROM sales
            {where_clause}
            GROUP BY strftime('%Y-%m', sale_date)
            ORDER BY month ASC
            """,
            params
        )

        monthly_performance = [
            dict(row) for row in cursor.fetchall()
        ]

        return {
            "overall": overall,
            "product_performance": product_performance,
            "region_performance": region_performance,
            "monthly_performance": monthly_performance
        }

    finally:
        connection.close()
