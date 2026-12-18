from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import text

from app.database.db import get_readonly_postgres_connection


def _json_safe_rows(rows):
    """Convert SQLAlchemy mapping rows into JSON-safe dictionaries."""
    result = []

    for row in rows:
        item = {}

        for key, value in row.items():
            if isinstance(value, Decimal):
                value = float(value)
            elif isinstance(value, (date, datetime)):
                value = value.isoformat()

            item[key] = value

        result.append(item)

    return result


def _build_filters(
    start_date=None,
    end_date=None,
    product=None,
    customer_state=None,
    warehouse_state=None
):
    conditions = []
    params = {}

    if start_date:
        conditions.append("o.order_date >= CAST(:start_date AS date)")
        params["start_date"] = start_date

    if end_date:
        conditions.append(
            "o.order_date < CAST(:end_date AS date) + INTERVAL '1 day'"
        )
        params["end_date"] = end_date

    if product:
        conditions.append("p.name = :product")
        params["product"] = product

    if customer_state:
        conditions.append(
            "LOWER(TRIM(c.state)) = LOWER(TRIM(:customer_state))"
        )
        params["customer_state"] = customer_state

    if warehouse_state:
        conditions.append(
            "LOWER(TRIM(w.state)) = LOWER(TRIM(:warehouse_state))"
        )
        params["warehouse_state"] = warehouse_state

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    return where_clause, params


def generate_sales_insights(
    overall,
    product_performance,
    customer_state_performance,
    monthly_performance,
    warehouse_state_performance=None
):
    insights = []

    warehouse_state_performance = warehouse_state_performance or []

    total_revenue = overall["total_revenue"]
    total_units = overall["total_units_sold"]
    total_transactions = overall["total_transactions"]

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

        if total_revenue > 0:
            contribution = (
                top_product["revenue"] / total_revenue
            ) * 100

            insights.append({
                "type": "product",
                "title": "Top Product Revenue Contribution",
                "description": (
                    f"{top_product['product']} contributes "
                    f"{contribution:.2f}% of total revenue."
                ),
                "value": round(contribution, 2)
            })

        if len(product_performance) > 1:
            lowest_product = min(
                product_performance,
                key=lambda item: item["revenue"]
            )

            insights.append({
                "type": "product",
                "title": "Lowest Performing Product",
                "description": (
                    f"{lowest_product['product']} generated "
                    f"₹{lowest_product['revenue']:,.2f} revenue."
                ),
                "value": lowest_product["product"]
            })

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

    if customer_state_performance:
        top_state = customer_state_performance[0]

        insights.append({
            "type": "customer_state",
            "title": "Top Customer State",
            "description": (
                f"{top_state['customer_state']} leads by customer "
                f"state with ₹{top_state['revenue']:,.2f} revenue."
            ),
            "value": top_state["customer_state"]
        })

    if warehouse_state_performance:
        top_state = warehouse_state_performance[0]

        insights.append({
            "type": "warehouse_state",
            "title": "Top Warehouse State",
            "description": (
                f"{top_state['warehouse_state']} leads by warehouse "
                f"state with ₹{top_state['revenue']:,.2f} revenue."
            ),
            "value": top_state["warehouse_state"]
        })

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
    customer_state=None,
    warehouse_state=None
):
    where_clause, params = _build_filters(
        start_date=start_date,
        end_date=end_date,
        product=product,
        customer_state=customer_state,
        warehouse_state=warehouse_state
    )

    from_clause = """
        FROM public.order_items oi
        JOIN public.orders o ON o.id = oi.order_id
        JOIN public.products p ON p.id = oi.product_id
        LEFT JOIN public.customers c ON c.id = o.customer_id
        LEFT JOIN public.warehouses w ON w.id = o.warehouse_id
    """

    queries = {
        "overall": f"""
            SELECT
                COUNT(DISTINCT o.id) AS total_transactions,
                COALESCE(SUM(oi.quantity), 0) AS total_units_sold,
                COALESCE(SUM(oi.line_total), 0) AS total_revenue
            {from_clause}
            {where_clause}
        """,
        "products": f"""
            SELECT
                p.name AS product,
                SUM(oi.quantity) AS units_sold,
                SUM(oi.line_total) AS revenue
            {from_clause}
            {where_clause}
            GROUP BY p.id, p.name
            ORDER BY revenue DESC, p.name ASC
        """,
        "customer_states": f"""
            SELECT
                COALESCE(NULLIF(TRIM(c.state), ''), 'Unknown')
                    AS customer_state,
                SUM(oi.quantity) AS units_sold,
                SUM(oi.line_total) AS revenue,
                COUNT(DISTINCT o.id) AS total_transactions
            {from_clause}
            {where_clause}
            GROUP BY COALESCE(NULLIF(TRIM(c.state), ''), 'Unknown')
            ORDER BY revenue DESC, customer_state ASC
        """,
        "warehouse_states": f"""
            SELECT
                COALESCE(NULLIF(TRIM(w.state), ''), 'Unknown')
                    AS warehouse_state,
                SUM(oi.quantity) AS units_sold,
                SUM(oi.line_total) AS revenue,
                COUNT(DISTINCT o.id) AS total_transactions
            {from_clause}
            {where_clause}
            GROUP BY COALESCE(NULLIF(TRIM(w.state), ''), 'Unknown')
            ORDER BY revenue DESC, warehouse_state ASC
        """,
        "monthly": f"""
            SELECT
                TO_CHAR(DATE_TRUNC('month', o.order_date), 'YYYY-MM')
                    AS month,
                SUM(oi.quantity) AS units_sold,
                SUM(oi.line_total) AS revenue,
                COUNT(DISTINCT o.id) AS total_transactions
            {from_clause}
            {where_clause}
            GROUP BY DATE_TRUNC('month', o.order_date)
            ORDER BY DATE_TRUNC('month', o.order_date) ASC
        """
    }

    with get_readonly_postgres_connection() as connection:
        overall_result = connection.execute(
            text(queries["overall"]), params
        ).mappings().one()

        overall = _json_safe_rows([overall_result])[0]

        product_performance = _json_safe_rows(
            connection.execute(
                text(queries["products"]), params
            ).mappings().all()
        )

        customer_state_performance = _json_safe_rows(
            connection.execute(
                text(queries["customer_states"]), params
            ).mappings().all()
        )

        warehouse_state_performance = _json_safe_rows(
            connection.execute(
                text(queries["warehouse_states"]), params
            ).mappings().all()
        )

        monthly_performance = _json_safe_rows(
            connection.execute(
                text(queries["monthly"]), params
            ).mappings().all()
        )

    insights = generate_sales_insights(
        overall,
        product_performance,
        customer_state_performance,
        monthly_performance,
        warehouse_state_performance
    )

    return {
        "overall": overall,
        "product_performance": product_performance,
        "customer_state_performance": customer_state_performance,
        "warehouse_state_performance": warehouse_state_performance,
        "monthly_performance": monthly_performance,
        "insights": insights
    }
