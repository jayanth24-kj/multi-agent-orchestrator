
import asyncio
import logging
import time


from app.config import settings
from app.utils.currency import format_currency_in_answer, format_indian_currency
from app.llm.provider import generate_response
from app.services.sql_query_service import generate_sql
from app.tools.sql_tools import execute_business_query


logger = logging.getLogger(__name__)

SQL_EXECUTION_TIMEOUT_SECONDS = 30




# --------------------------------------------------
# NATURAL LANGUAGE RESPONSE GENERATION
# --------------------------------------------------

async def generate_natural_language_answer(
    user_question: str,
    query_results: list,
    chat_history: list[dict] | None = None
) -> dict:
    """Generate a deterministic answer directly from authoritative SQL rows."""

    if not isinstance(query_results, list):
        raise ValueError("SQL results must be a list")

    if not query_results:
        return {
            "answer": "No matching records were found for your question.",
            "data": []
        }

    if not all(isinstance(row, dict) for row in query_results):
        raise ValueError("SQL results must contain dictionary records")

    def format_value(key, value):
        if value is None:
            return "N/A"

        if isinstance(value, bool):
            return str(value)

        normalized_key = key.lower()

        monetary_terms = (
            "revenue", "sales", "amount", "price",
            "cost", "line_total", "total_value"
        )

        if any(term in normalized_key for term in monetary_terms):
            try:
                return format_indian_currency(value)
            except (TypeError, ValueError):
                return str(value)

        if isinstance(value, (int, float)):
            if float(value).is_integer():
                return f"{int(value):,}"
            return f"{value:,.2f}"

        return str(value)

    def readable_key(key):
        return key.replace("_", " ")

    label_candidates = (
        "category", "product", "region", "name",
        "department", "customer", "month", "year"
    )

    available_keys = query_results[0].keys()

    label_key = next(
        (key for key in label_candidates if key in available_keys),
        None
    )

    lines = []

    for index, row in enumerate(query_results, start=1):
        label = (
            str(row[label_key])
            if label_key and row.get(label_key) is not None
            else f"Record {index}"
        )

        values = []

        for key, value in row.items():
            if key == label_key:
                continue

            values.append(
                f"{readable_key(key)}: {format_value(key, value)}"
            )

        if values:
            lines.append(f"{label}: " + ", ".join(values))
        else:
            lines.append(label)

    if len(query_results) == 1:
        answer = lines[0]
    else:
        dimension = (
            readable_key(label_key)
            if label_key
            else "records"
        )

        answer = (
            f"Returned {len(query_results)} {dimension} records.\n"
            + "\n".join(lines)
        )

    answer = format_currency_in_answer(answer)

    return {
        "answer": answer,
        "data": query_results
    }


# --------------------------------------------------
# SQL AGENT
# --------------------------------------------------

async def run_sql_agent(
    user_question: str,
    chat_history: list[dict] | None = None
):

    # STEP 1: Generate SQL

    stage_started = time.perf_counter()

    sql_query = await generate_sql(
        user_question,
        chat_history
    )

    logger.info(
        "SQL generation completed | duration=%.3fs",
        time.perf_counter() - stage_started
    )

    # STEP 2: Execute SQL directly through the read-only database tool

    try:
        stage_started = time.perf_counter()

        result = await asyncio.wait_for(
            asyncio.to_thread(execute_business_query, sql_query),
            timeout=SQL_EXECUTION_TIMEOUT_SECONDS
        )

        logger.info(
            "Database tool execution completed | duration=%.3fs",
            time.perf_counter() - stage_started
        )

        if (
            not isinstance(result, dict)
            or result.get("status") != "ok"
            or not isinstance(result.get("rows"), list)
        ):
            raise ValueError("Invalid database tool response.")

        query_results = result["rows"]

        if not all(isinstance(row, dict) for row in query_results):
            raise ValueError("Invalid database query records.")

    except Exception as exc:
        logger.error(
            "SQL execution failed | error_type=%s",
            type(exc).__name__
        )
        raise RuntimeError(
            "Unable to execute the generated SQL query."
        ) from None

    # STEP 3: Generate natural-language answer

    stage_started = time.perf_counter()

    answer_result = await generate_natural_language_answer(
        user_question,
        query_results,
        chat_history
    )

    logger.info(
        "Natural-language response completed | duration=%.3fs",
        time.perf_counter() - stage_started
    )

    # STEP 4: Return structured response

    return {
        "question": user_question,
        "generated_sql": sql_query,
        "answer": answer_result["answer"],
        "total_records": len(query_results),
        "data": query_results
    }
