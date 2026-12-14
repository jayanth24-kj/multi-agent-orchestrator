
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
You are an expert SQLite query generator.

Convert the user's question into a valid SQLite SELECT query.

DATABASE SCHEMA:

Table: sales
Columns:
- id INTEGER
- product TEXT
- region TEXT
- quantity INTEGER
- unit_price REAL
- sale_date TEXT

IMPORTANT BUSINESS LOGIC:

Revenue = quantity * unit_price

CONVERSATION HISTORY:
{history_text}

CURRENT USER QUESTION:
{user_question}

RULES:

1. Use only the sales table.
2. Generate SELECT queries only.
3. Never generate INSERT, UPDATE, DELETE, DROP,
   ALTER, TRUNCATE, or other write operations.
4. Revenue must always be calculated as:
   SUM(quantity * unit_price)
   when aggregating revenue.
5. Use GROUP BY for product or region aggregations.
6. Use ORDER BY for rankings.
7. Use LIMIT when the user asks for the highest,
   lowest, top, or bottom results.
8. When ranking products by revenue, return:
   product and revenue.
9. When ranking regions by revenue, return:
   region and revenue.
10. When comparing products or regions, return
    their names and revenue values.
11. When asked for total revenue, return the
    calculated total revenue.
12. Resolve references like "it", "its", "that product"
    using conversation history.
13. If the previous answer identified a product and
    the user asks a follow-up about it, filter using
    WHERE product = '<identified product>'.
14. Do not invent table names or columns.
15. Return valid JSON only.

EXAMPLES:

Question: Which product has the highest revenue?

SQL:
SELECT
    product,
    SUM(quantity * unit_price) AS revenue
FROM sales
GROUP BY product
ORDER BY revenue DESC
LIMIT 1;

Question: Compare the top two products by revenue.

SQL:
SELECT
    product,
    SUM(quantity * unit_price) AS revenue
FROM sales
GROUP BY product
ORDER BY revenue DESC
LIMIT 2;

Question: Which region generated the highest revenue?

SQL:
SELECT
    region,
    SUM(quantity * unit_price) AS revenue
FROM sales
GROUP BY region
ORDER BY revenue DESC
LIMIT 1;

Question: What is the total revenue?

SQL:
SELECT
    SUM(quantity * unit_price) AS total_revenue
FROM sales;

Required JSON format:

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
