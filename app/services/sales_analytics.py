
from app.database.db import get_connection


def generate_sales_insights(
    overall,
    product_performance,
    region_performance,
    monthly_performance
):
    insights = []

    total_revenue = overall["total_revenue"]
    total_units = overall["total_units_sold"]
    total_transactions = overall["total_transactions"]

    # --------------------------------------------------
    # 1. OVERALL PERFORMANCE
    # --------------------------------------------------

    if total_transactions > 0:
        average_order_value = total_revenue / total_transactions

        insights.append({
            "type": "overview",
            "title": "Average Transaction Value",
            "description": (
                f"The average transaction value is "
                f"₹{average_order_value:,.2f}."
            ),
            "value": round(average_order_value, 2)
        })

        units_per_transaction = total_units / total_transactions

        insights.append({
            "type": "overview",
            "title": "Units Per Transaction",
            "description": (
                f"An average of {units_per_transaction:.2f} units "
                f"are sold per transaction."
            ),
            "value": round(units_per_transaction, 2)
        })

    # --------------------------------------------------
    # 2. PRODUCT PERFORMANCE
    # --------------------------------------------------

    if product_performance:
        top_product = product_performance[0]

        insights.append({
            "type": "product",
            "title": "Top Performing Product",
            "description": (
                f"{top_product['product']} is the leading product "
                f"with ₹{top_product['revenue']:,.2f} revenue "
                f"and {top_product['units_sold']} units sold."
            ),
            "value": top_product["product"]
        })

        # Top product revenue contribution
        if total_revenue > 0:
            product_contribution = (
                top_product["revenue"] / total_revenue
            ) * 100

            insights.append({
                "type": "product",
                "title": "Top Product Revenue Contribution",
                "description": (
                    f"{top_product['product']} contributes "
                    f"{product_contribution:.2f}% of total revenue."
                ),
                "value": round(product_contribution, 2)
            })

        # Lowest-performing product
        lowest_product = min(
            product_performance,
            key=lambda item: item["revenue"]
        )

        if len(product_performance) > 1:
            insights.append({
                "type": "product",
                "title": "Lowest Performing Product",
                "description": (
                    f"{lowest_product['product']} generated "
                    f"₹{lowest_product['revenue']:,.2f} revenue."
                ),
                "value": lowest_product["product"]
            })

            # Actionable recommendation
            insights.append({
                "type": "recommendation",
                "title": "Product Performance Recommendation",
                "description": (
                    f"Review pricing, marketing, and inventory "
                    f"for {lowest_product['product']} to identify "
                    f"opportunities to improve its performance."
                ),
                "value": lowest_product["product"]
            })

    # --------------------------------------------------
    # 3. REGION PERFORMANCE
    # --------------------------------------------------

    if region_performance:
        top_region = region_performance[0]

        insights.append({
            "type": "region",
            "title": "Top Performing Region",
            "description": (
                f"{top_region['region']} leads with "
                f"₹{top_region['revenue']:,.2f} revenue."
            ),
            "value": top_region["region"]
        })

        # Top region revenue contribution
        if total_revenue > 0:
            region_contribution = (
                top_region["revenue"] / total_revenue
            ) * 100

            insights.append({
                "type": "region",
                "title": "Top Region Revenue Contribution",
                "description": (
                    f"{top_region['region']} contributes "
                    f"{region_contribution:.2f}% of total revenue."
                ),
                "value": round(region_contribution, 2)
            })

    # --------------------------------------------------
    # 4. MONTHLY REVENUE COMPARISON
    # --------------------------------------------------

    if len(monthly_performance) >= 2:
        previous_month = monthly_performance[-2]
        current_month = monthly_performance[-1]

        previous_revenue = previous_month["revenue"]
        current_revenue = current_month["revenue"]

        if previous_revenue > 0:
            revenue_change = (
                (current_revenue - previous_revenue)
                / previous_revenue
            ) * 100

            if revenue_change > 0:
                direction = "increased"
            elif revenue_change < 0:
                direction = "decreased"
            else:
                direction = "remained unchanged"

            insights.append({
                "type": "comparison",
                "title": "Monthly Revenue Change",
                "description": (
                    f"Revenue {direction} by "
                    f"{abs(revenue_change):.2f}% in "
                    f"{current_month['month']} compared with "
                    f"{previous_month['month']}."
                ),
                "value": round(revenue_change, 2)
            })

        elif current_revenue > 0:
            insights.append({
                "type": "comparison",
                "title": "Monthly Revenue Change",
                "description": (
                    f"Revenue was ₹{current_revenue:,.2f} in "
                    f"{current_month['month']}, compared with "
                    f"no recorded revenue in "
                    f"{previous_month['month']}."
                ),
                "value": None
            })

    # --------------------------------------------------
    # 5. NO SALES DATA
    # --------------------------------------------------

    if not insights:
        insights.append({
            "type": "overview",
            "title": "No Sales Data",
            "description": (
                "No sales data is available for the selected filters."
            ),
            "value": None
        })

    return insights


def get_sales_summary(
    start_date=None,
    end_date=None,
    product=None,
    region=None
):
    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Shared filters for all analytics queries.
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

        # 5. Generate insights using filtered analytics data
        insights = generate_sales_insights(
            overall,
            product_performance,
            region_performance,
            monthly_performance
        )

        return {
            "overall": overall,
            "product_performance": product_performance,
            "region_performance": region_performance,
            "monthly_performance": monthly_performance,
            "insights": insights
        }

    finally:
        connection.close()
