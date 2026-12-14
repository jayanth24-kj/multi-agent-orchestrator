
from app.database.db import get_connection


def get_sales_summary():

    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Overall sales performance
        cursor.execute("""
            SELECT
                COUNT(*) AS total_transactions,
                SUM(quantity) AS total_units_sold,
                SUM(quantity * unit_price) AS total_revenue
            FROM sales
        """)

        overall = dict(cursor.fetchone())

        # Product-wise performance
        cursor.execute("""
            SELECT
                product,
                SUM(quantity) AS units_sold,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            GROUP BY product
            ORDER BY revenue DESC
        """)

        product_performance = [
            dict(row) for row in cursor.fetchall()
        ]

        # Region-wise performance
        cursor.execute("""
            SELECT
                region,
                SUM(quantity) AS units_sold,
                SUM(quantity * unit_price) AS revenue
            FROM sales
            GROUP BY region
            ORDER BY revenue DESC
        """)

        region_performance = [
            dict(row) for row in cursor.fetchall()
        ]

        return {
            "overall": overall,
            "product_performance": product_performance,
            "region_performance": region_performance
        }

    finally:
        connection.close()
