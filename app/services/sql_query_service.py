import json
import re

from app.llm.provider import generate_response


async def generate_sql(
    user_question: str,
    chat_history: list[dict] | None = None
) -> str:

    history_text = json.dumps(
        chat_history or [],
        ensure_ascii=False
    )

    prompt = f"""
You are an expert PostgreSQL query generator for a business analytics platform.
Convert the user's question into exactly one valid PostgreSQL read-only SELECT query.

DATABASE SCHEMA
Use only these public-schema tables and columns:

1. public.campaigns: id, campaign_code, name, channel, start_date, end_date, budget, status, created_at, updated_at
2. public.categories: id, category_code, name, description, parent_id, is_active, created_at, updated_at
3. public.customers: id, customer_code, first_name, last_name, email, phone, city, state, country, postal_code, signup_date, segment, is_active, created_at, updated_at
4. public.inventory_balances: id, warehouse_id, product_id, quantity_on_hand, quantity_reserved, reorder_level, created_at, updated_at
5. public.inventory_movements: id, warehouse_id, product_id, movement_type, quantity, reference_type, reference_id, occurred_at, created_at, updated_at
6. public.order_items: id, order_id, product_id, quantity, unit_price, unit_cost, discount_amount, line_total
7. public.orders: id, order_number, customer_id, warehouse_id, campaign_id, order_date, status, currency, subtotal, discount_amount, tax_amount, shipping_amount, total_amount, created_at, updated_at
8. public.payments: id, order_id, payment_reference, method, status, amount, currency, paid_at, created_at, updated_at
9. public.products: id, sku, name, description, category_id, supplier_id, unit_cost, list_price, weight_kg, is_active, created_at, updated_at
10. public.return_items: id, return_id, order_item_id, quantity, refund_amount
11. public.returns: id, return_number, order_id, customer_id, status, reason, requested_at, approved_at, received_at, refund_amount, created_at, updated_at
12. public.shipments: id, order_id, warehouse_id, tracking_number, carrier, status, shipped_at, delivered_at, shipping_cost, created_at, updated_at
13. public.suppliers: id, supplier_code, name, contact_name, contact_email, phone, city, state, country, lead_time_days, is_active, created_at, updated_at
14. public.warehouses: id, warehouse_code, name, city, state, country, capacity_units, is_active, created_at, updated_at

RELATIONSHIPS
- products.category_id = categories.id; products.supplier_id = suppliers.id
- orders.customer_id = customers.id; orders.warehouse_id = warehouses.id; orders.campaign_id = campaigns.id
- order_items.order_id = orders.id; order_items.product_id = products.id
- payments.order_id = orders.id; shipments.order_id = orders.id; shipments.warehouse_id = warehouses.id
- returns.order_id = orders.id; returns.customer_id = customers.id
- return_items.return_id = returns.id; return_items.order_item_id = order_items.id
- inventory_movements.warehouse_id = warehouses.id; inventory_movements.product_id = products.id
- inventory_balances.warehouse_id = warehouses.id; inventory_balances.product_id = products.id

BUSINESS DEFINITIONS
- Sales revenue = SUM(order_items.line_total). Never calculate it as quantity * unit_price; line_total already includes applicable discounts.
- Units sold = SUM(order_items.quantity).
- Average revenue per unit = SUM(order_items.line_total) / NULLIF(SUM(order_items.quantity), 0).
- Order-item count = COUNT(*); distinct order count = COUNT(DISTINCT order_id).
- Product names are products.name.
- Customer geography uses customers.state; warehouse geography uses warehouses.state.
- Customer-state sales and warehouse-state sales are separate dimensions. Never combine their totals or present them as one regional total.
- There is no sales table and no region column. Never invent tables, columns, relationships, or metrics.

CONVERSATION HISTORY
{history_text}

CURRENT USER QUESTION
{user_question}

QUERY RULES
1. Generate one read-only SELECT statement; WITH is allowed only for a SELECT-based CTE query.
2. Use only the listed public tables, columns, and relationships. Use PostgreSQL syntax, never SQLite syntax.
3. Never generate write or administrative operations such as INSERT, UPDATE, DELETE, MERGE, DROP, ALTER, TRUNCATE, CREATE, GRANT, or REVOKE.
4. Use the business definitions above exactly. Never confuse the two: revenue ranking and units-sold ranking are distinct.
5. Use GROUP BY for aggregations, ORDER BY for rankings, and LIMIT for top/bottom/highest/lowest requests. Rank by the metric the user actually requested.
6. For customer-state questions, join customers to orders to order_items and use customers.state. For warehouse-state questions, join warehouses to orders to order_items and use warehouses.state.
7. Apply the requested geography filter consistently to every part of a multi-metric query. Do not substitute customer state for warehouse state, or vice versa.
8. If the user says only "region" without identifying the geography dimension, do not guess; clarification is required.
9. Resolve references such as "it", "its", and "that product" from history only when unambiguous.
10. Use safe SQL literals. Return valid JSON only, without markdown or commentary.

EXAMPLES

Question: Which product generated the highest revenue?
SQL:
SELECT p.name AS product, SUM(oi.line_total) AS revenue
FROM public.order_items AS oi
JOIN public.products AS p ON p.id = oi.product_id
GROUP BY p.name
ORDER BY revenue DESC, p.name
LIMIT 1;

Question: Which product sold the most units?
SQL:
SELECT p.name AS product, SUM(oi.quantity) AS units_sold
FROM public.order_items AS oi
JOIN public.products AS p ON p.id = oi.product_id
GROUP BY p.name
ORDER BY units_sold DESC, p.name
LIMIT 1;

REQUIRED JSON FORMAT:
{{
    "sql": "SELECT ..."
}}
"""
    response = await generate_response(
        prompt,
        agent_name="sql_agent"
    )

    try:
        result = json.loads(response)
    except json.JSONDecodeError as error:
        raise ValueError(
            "LLM returned invalid JSON"
        ) from error

    sql_query = result.get("sql")

    if (
        not isinstance(sql_query, str)
        or not sql_query.strip()
    ):
        raise ValueError(
            "LLM did not generate a valid SQL query"
        )

    sql_query = sql_query.strip()

    if not re.match(r"^(SELECT|WITH)\b", sql_query, re.IGNORECASE):
        raise ValueError(
            "Only SELECT or WITH queries are permitted"
        )

    return sql_query