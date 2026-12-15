
import json
import logging
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.config import settings
from app.utils.currency import format_currency_in_answer
from app.llm.provider import generate_response
from app.services.sql_query_service import generate_sql


logger = logging.getLogger(__name__)


# --------------------------------------------------
# MCP SERVER CONFIGURATION
# --------------------------------------------------

# Explicitly pass the main application's environment
# to the MCP subprocess.

mcp_environment = os.environ.copy()

# Ensure both FastAPI and MCP use the same database directory.
mcp_environment["DATA_DIR"] = str(settings.DATA_DIR)

server_params = StdioServerParameters(
    command=sys.executable,
    args=["-m", "app.mcp_server.server"],
    env=mcp_environment
)

logger.info(
    "MCP server configured | Python=%s | DATA_DIR=%s",
    sys.executable,
    settings.DATA_DIR
)


# --------------------------------------------------
# NATURAL LANGUAGE RESPONSE GENERATION
# --------------------------------------------------

async def generate_natural_language_answer(
    user_question: str,
    query_results: list,
    chat_history: list[dict] | None = None
) -> dict:

    history_text = json.dumps(
        chat_history or [],
        ensure_ascii=False
    )

    results_text = json.dumps(
        query_results,
        ensure_ascii=False,
        default=str
    )

    prompt = f"""
You are a professional business data analyst.

Answer the user's question using ONLY the SQL results provided.

USER QUESTION:
{user_question}

CONVERSATION HISTORY:
{history_text}

SQL RESULTS:
{results_text}

INSTRUCTIONS:

1. Answer the exact question asked.
2. Explain the important findings in clear, natural language.
3. Perform arithmetic calculations when required.
4. For comparisons, calculate the exact difference.
5. Include relevant figures from the SQL results.
6. Never invent data or assume missing values.
7. If the results are empty, clearly explain that no matching records were found.
8. Keep the answer concise and useful.
9. Preserve the actual values from the SQL results.
10. All monetary amounts are in Indian Rupees (INR).
11. Use the ₹ symbol for monetary amounts. Never use $ or USD.
12. Use Indian number formatting for monetary amounts.

Return ONLY one valid JSON object in this format:

{{
    "answer": "Your complete natural-language answer",
    "data": []
}}

The data field must contain the SQL result records exactly as supplied.
"""

    response = await generate_response(
        prompt,
        system_instruction=(
            "You are a reliable business analytics assistant. "
            "Never fabricate database results. "
            "All monetary amounts must use Indian Rupees (INR). "
            "Return valid JSON only."
        ),
        json_mode=True,
        agent_name="sql_agent_response"
    )

    try:
        result = json.loads(response)

    except json.JSONDecodeError as exc:
        raise ValueError(
            "SQL agent returned invalid answer JSON"
        ) from exc

    answer = result.get("answer")
    data = result.get("data")

    if not isinstance(answer, str) or not answer.strip():
        raise ValueError(
            "SQL agent did not generate a valid answer"
        )

    if not isinstance(data, list):
        raise ValueError(
            "SQL agent returned invalid data"
        )

    # Deterministically correct dollar-formatted amounts.
    answer = format_currency_in_answer(answer)

    return {
        "answer": answer,
        "data": data
    }


# --------------------------------------------------
# SQL AGENT
# --------------------------------------------------

async def run_sql_agent(
    user_question: str,
    chat_history: list[dict] | None = None
):

    # STEP 1: Generate SQL

    sql_query = await generate_sql(
        user_question,
        chat_history
    )

    # STEP 2: Execute SQL through MCP

    try:

        async with stdio_client(server_params) as (read, write):

            async with ClientSession(read, write) as session:

                await session.initialize()

                result = await session.call_tool(
                    "execute_sales_query",
                    arguments={
                        "query": sql_query
                    }
                )

                if result.isError:

                    error_messages = [
                        item.text
                        for item in result.content
                        if hasattr(item, "text")
                    ]

                    error_detail = "\n".join(error_messages)

                    logger.error(
                        "MCP tool execution returned an error. "
                        "Generated SQL: %s | MCP Error: %s",
                        sql_query,
                        error_detail or "No error details returned"
                    )

                    raise RuntimeError(
                        f"MCP SQL execution failed: {error_detail}"
                    )

                query_results = []

                for item in result.content:

                    if hasattr(item, "text"):

                        parsed_result = json.loads(item.text)

                        if isinstance(parsed_result, list):
                            query_results.extend(parsed_result)

                        else:
                            query_results.append(parsed_result)

                if not query_results:
                    query_results = []

    except Exception as exc:

        logger.exception(
            "SQL execution failed for question: %s",
            user_question
        )

        raise RuntimeError(
            f"Unable to execute the generated SQL query: {exc}"
        ) from exc

    # STEP 3: Generate natural-language answer

    answer_result = await generate_natural_language_answer(
        user_question,
        query_results,
        chat_history
    )

    # STEP 4: Return structured response

    return {
        "question": user_question,
        "generated_sql": sql_query,
        "answer": answer_result["answer"],
        "total_records": len(query_results),
        "data": query_results
    }
