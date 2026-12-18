
import os
import json
import asyncio
import re
import logging
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from langchain_core.messages import AIMessage

from app.services.sales_analytics import get_sales_summary
from app.llm.provider import generate_response
from app.orchestrator.state import AgentState
from app.services.sql_agent import run_sql_agent
from app.utils.currency import format_currency_in_answer


logger = logging.getLogger(__name__)


# --------------------------------------------------
# MCP SERVER CONFIGURATION
# --------------------------------------------------

server_params = StdioServerParameters(
    command="python",
    args=["-m", "app.mcp_server.server"],
    env=os.environ.copy()
)

MCP_INITIALIZATION_TIMEOUT_SECONDS = 15
MCP_TOOL_TIMEOUT_SECONDS = 30


# --------------------------------------------------
# JSON HELPER
# --------------------------------------------------

def parse_json_response(response: str) -> dict:

    try:
        result = json.loads(response)

        if not isinstance(result, dict):
            raise ValueError("Expected a JSON object")

        return result

    except (json.JSONDecodeError, TypeError):
        raise ValueError("LLM returned invalid JSON response")


# --------------------------------------------------
# CONVERSATION HISTORY HELPER
# --------------------------------------------------

def build_chat_history(messages, limit=6):

    history = []

    for message in messages[-limit:]:

        content = message.content

        if isinstance(content, list):

            content = " ".join(
                str(item.get("text", item))
                if isinstance(item, dict)
                else str(item)
                for item in content
            )

        content = str(content)

        if message.type == "human":
            role = "user"

        elif message.type == "ai":

            role = "assistant"

            try:
                previous_response = json.loads(content)

                if isinstance(previous_response, dict):
                    content = previous_response.get(
                        "answer",
                        content
                    )

            except (json.JSONDecodeError, TypeError):
                pass

        else:
            role = message.type

        history.append({
            "role": role,
            "content": content[:1500]
        })

    return history


# --------------------------------------------------
# MCP TOOL CALL HELPER
# --------------------------------------------------

def _parse_mcp_tool_result(result, tool_name: str):
    """Extract text or structured content from an MCP tool result."""
    if getattr(result, "isError", False):
        raise RuntimeError(f"MCP tool execution failed: {tool_name}")

    parsed_results = []
    for item in getattr(result, "content", None) or []:
        item_text = getattr(item, "text", None)
        if not isinstance(item_text, str):
            continue

        try:
            parsed_results.append(json.loads(item_text))
        except json.JSONDecodeError:
            logger.info(
                "MCP response is not JSON | tool=%s | text_length=%s",
                tool_name,
                len(item_text)
            )
            parsed_results.append(item_text)

    if parsed_results:
        return parsed_results[0] if len(parsed_results) == 1 else parsed_results

    structured_content = getattr(result, "structuredContent", None)
    if structured_content is not None:
        return structured_content

    raise RuntimeError(f"MCP tool returned an empty response: {tool_name}")

async def call_mcp_tool(tool_name: str, arguments: dict | None = None):
    tool_start = time.perf_counter()

    logger.info("MCP tool started | tool=%s", tool_name)

    try:
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:

                await asyncio.wait_for(
                    session.initialize(),
                    timeout=MCP_INITIALIZATION_TIMEOUT_SECONDS
                )

                result = await asyncio.wait_for(
                    session.call_tool(
                        tool_name,
                        arguments=arguments or {}
                    ),
                    timeout=MCP_TOOL_TIMEOUT_SECONDS
                )

                tool_result = _parse_mcp_tool_result(result, tool_name)


                duration = time.perf_counter() - tool_start

                logger.info(
                    "MCP tool completed | tool=%s | duration=%.3fs",
                    tool_name,
                    duration
                )

                return tool_result

    except Exception as exc:

        duration = time.perf_counter() - tool_start

        logger.error(
            "MCP tool failed | tool=%s | duration=%.3fs | error_type=%s",
            tool_name,
            duration,
            type(exc).__name__
        )

        raise RuntimeError(
            f"Unable to execute MCP tool '{tool_name}'."
        ) from None

# --------------------------------------------------
# SALES ANALYTICS NODE
# --------------------------------------------------

async def sales_analytics_node(state: AgentState):

    node_start = time.perf_counter()

    logger.info("Sales analytics agent started")

    user_message = str(
        state.get("user_message", "")
    ).lower()

    monthly_patterns = [
        r"\bmonthly\b",
        r"\bmonth[- ]by[- ]month\b",
        r"\beach month\b",
        r"\bper month\b",
    ]

    has_monthly_intent = any(
        re.search(pattern, user_message)
        for pattern in monthly_patterns
    )

    has_other_analytics_dimension = bool(
        re.search(
            r"\b(overall|executive|complete|full|dashboard|product|regional|region|combined|comprehensive)\b",
            user_message
        )
    )

    monthly_only = (
        has_monthly_intent
        and not has_other_analytics_dimension
    )


    analytics_data = await asyncio.to_thread(
        get_sales_summary
    )

    if monthly_only:
        task_instructions = """
1. Write an executive summary of monthly sales performance.
2. Explain monthly revenue and units sold for each month.
3. Identify the highest and lowest revenue months.
4. Compare consecutive months using actual values.
5. Mention limitations if the number of months is small.

Do not include product performance analysis.
Do not include regional performance analysis.
Do not generate general product or regional recommendations.
Use only monthly_performance for your analysis.
"""
    else:
        task_instructions = """
1. Write an executive summary of overall sales performance.
2. Identify important product performance findings.
3. Identify important regional performance findings.
4. Explain monthly revenue trends.
5. Identify potential business risks or areas needing attention.
6. Provide practical business recommendations.
"""

    prompt_data = (
        {
            "monthly_performance": analytics_data.get(
                "monthly_performance", []
            )
        }
        if monthly_only
        else analytics_data
    )

    prompt = f"""
Analyze the following sales analytics data.

SALES ANALYTICS DATA:
{json.dumps(prompt_data, indent=2, default=str)}

Your tasks:

{task_instructions}

STRICT RULES:
- Use only the supplied analytics data.
- Never invent revenue, quantities, percentages, or trends.
- Do not assume growth or decline without comparing actual values.
- If data is insufficient, explicitly mention it.
- Keep explanations clear and business-oriented.
- All monetary values must be expressed in INR.
- Never use $, USD, or any other currency symbol.
- Preserve the exact numerical values from the supplied data.
- Never add, remove, duplicate, or change digits in a numerical value.
- The canonical total unit count is analytics_data["overall"]["total_units_sold"].
- Never confuse total units sold with revenue or transaction counts.
- For monthly-only analysis, use monthly_performance exclusively.
- Do not introduce product or regional findings in monthly-only analysis.
- Use ₹ or INR when describing revenue.

Return a JSON object with this structure:

{{
    "executive_summary": "string",
    "key_findings": ["string"],
    "risks": ["string"],
    "recommendations": ["string"]
}}
"""

    system_instruction = """
You are a senior business intelligence analyst.

Analyze SQL-generated sales metrics and explain
their business meaning accurately.

Never fabricate numerical values.
Use only the supplied data.
Return valid JSON.
"""

    if monthly_only:
        logger.info(
            "Skipping LLM explanation for monthly-only analytics; "
            "using deterministic SQL-derived findings."
        )
        business_analysis = {
            "executive_summary": "",
            "key_findings": [],
            "risks": [],
            "recommendations": []
        }
    else:
        try:
            response = await generate_response(
                prompt=prompt,
                system_instruction=system_instruction,
                json_mode=True,
                agent_name="sales_analytics"
            )
            business_analysis = parse_json_response(response)

        except Exception as exc:
            logger.error(
                "Sales analytics LLM analysis failed | error_type=%s",
                type(exc).__name__
            )
            business_analysis = {
                "executive_summary": (
                    "Numerical sales analytics were generated "
                    "successfully, but the AI explanation "
                    "is temporarily unavailable."
                ),
                "key_findings": [],
                "risks": [],
                "recommendations": []
            }
    # --------------------------------------------------
    # DETERMINISTIC EXECUTIVE SUMMARY
    # --------------------------------------------------

    overall = analytics_data.get("overall", {})

    total_revenue = float(
        overall.get("total_revenue", 0) or 0
    )

    total_units = int(
        overall.get("total_units_sold", 0) or 0
    )

    total_transactions = int(
        overall.get("total_transactions", 0) or 0
    )

    if monthly_only:

        monthly_rows = analytics_data.get(
            "monthly_performance", []
        )

        monthly_revenue = sum(
            float(row.get("revenue", 0) or 0)
            for row in monthly_rows
        )

        monthly_units = sum(
            int(row.get("units_sold", 0) or 0)
            for row in monthly_rows
        )

        monthly_transactions = sum(
            int(row.get("total_transactions", 0) or 0)
            for row in monthly_rows
        )

        # Calculate monthly average transaction value from SQL metrics.
        for row in monthly_rows:
            row_revenue = float(row.get("revenue", 0) or 0)
            row_transactions = int(
                row.get("total_transactions", 0) or 0
            )

            row["average_transaction_value"] = (
                round(row_revenue / row_transactions, 2)
                if row_transactions > 0
                else 0.0
            )

        business_analysis["executive_summary"] = (
            f"Monthly sales analysis covers "
            f"{len(monthly_rows)} months, with "
            f"{monthly_units:,} units sold across "
            f"{monthly_transactions} transactions, "
            f"generating INR {monthly_revenue:,.2f}."
        )

        # Generate monthly findings directly from SQL results.
        # This prevents contradictory or inaccurate LLM-generated metrics.
        if monthly_rows:

            highest_revenue_month = max(
                monthly_rows,
                key=lambda row: float(row.get("revenue", 0) or 0)
            )

            lowest_revenue_month = min(
                monthly_rows,
                key=lambda row: float(row.get("revenue", 0) or 0)
            )

            highest_units_month = max(
                monthly_rows,
                key=lambda row: int(row.get("units_sold", 0) or 0)
            )

            lowest_units_month = min(
                monthly_rows,
                key=lambda row: int(row.get("units_sold", 0) or 0)
            )

            monthly_findings = [
                (
                    f"{highest_revenue_month.get('month')}: "
                    f"highest monthly revenue of INR "
                    f"{float(highest_revenue_month.get('revenue', 0) or 0):,.2f}."
                ),
                (
                    f"{lowest_revenue_month.get('month')}: "
                    f"lowest monthly revenue of INR "
                    f"{float(lowest_revenue_month.get('revenue', 0) or 0):,.2f}."
                ),
                (
                    f"{highest_units_month.get('month')}: "
                    f"highest monthly unit sales of "
                    f"{int(highest_units_month.get('units_sold', 0) or 0):,} units."
                ),
                (
                    f"{lowest_units_month.get('month')}: "
                    f"lowest monthly unit sales of "
                    f"{int(lowest_units_month.get('units_sold', 0) or 0):,} units."
                )
            ]

            # Compare every consecutive month in chronological order.
            for previous_month, latest_month in zip(
                monthly_rows,
                monthly_rows[1:]
            ):

                previous_revenue = float(
                    previous_month.get("revenue", 0) or 0
                )
                latest_revenue = float(
                    latest_month.get("revenue", 0) or 0
                )

                previous_units = int(
                    previous_month.get("units_sold", 0) or 0
                )
                latest_units = int(
                    latest_month.get("units_sold", 0) or 0
                )

                previous_atv = float(
                    previous_month.get("average_transaction_value", 0) or 0
                )
                latest_atv = float(
                    latest_month.get("average_transaction_value", 0) or 0
                )

                revenue_change = latest_revenue - previous_revenue
                units_change = latest_units - previous_units
                atv_change = latest_atv - previous_atv

                revenue_growth = (
                    (revenue_change / previous_revenue) * 100
                    if previous_revenue != 0
                    else None
                )

                units_growth = (
                    (units_change / previous_units) * 100
                    if previous_units != 0
                    else None
                )

                atv_growth = (
                    (atv_change / previous_atv) * 100
                    if previous_atv != 0
                    else None
                )

                previous_label = previous_month.get("month")
                latest_label = latest_month.get("month")

                revenue_comparison = (
                    f"INR {revenue_change:+,.2f} "
                    f"({revenue_growth:+.2f}%)"
                    if revenue_growth is not None
                    else f"INR {revenue_change:+,.2f} (percentage unavailable)"
                )

                units_comparison = (
                    f"{units_change:+,} units "
                    f"({units_growth:+.2f}%)"
                    if units_growth is not None
                    else f"{units_change:+,} units (percentage unavailable)"
                )

                atv_comparison = (
                    f"INR {atv_change:+,.2f} "
                    f"({atv_growth:+.2f}%)"
                    if atv_growth is not None
                    else f"INR {atv_change:+,.2f} (percentage unavailable)"
                )

                monthly_findings.extend([
                    (
                        f"Revenue change from {previous_label} to "
                        f"{latest_label}: {revenue_comparison}."
                    ),
                    (
                        f"Unit sales change from {previous_label} to "
                        f"{latest_label}: {units_comparison}."
                    ),
                    (
                        f"Average transaction value change from "
                        f"{previous_label} to {latest_label}: "
                        f"{atv_comparison}."
                    )
                ])

            business_analysis["key_findings"] = monthly_findings

        else:
            business_analysis["key_findings"] = []

        business_analysis["risks"] = []
        business_analysis["recommendations"] = []

    else:

        average_transaction = (
            total_revenue / total_transactions
            if total_transactions else 0
        )

        average_units = (
            total_units / total_transactions
            if total_transactions else 0
        )

        business_analysis["executive_summary"] = (
            f"Overall sales performance across "
            f"{total_transactions} transactions resulted in "
            f"{total_units:,} units sold and revenue of "
            f"INR {total_revenue:,.2f}. "
            f"The average transaction value is "
            f"INR {average_transaction:,.2f}, with an average "
            f"of {average_units:.2f} units per transaction."
        )

    logger.info(
        "Sales analytics agent completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": {
            "analytics_data": analytics_data,
            "business_analysis": business_analysis,
            "report_type": "monthly" if monthly_only else "overall"
        }
    }


# --------------------------------------------------
# SUPERVISOR NODE
# --------------------------------------------------

async def supervisor_node(state: AgentState):

    node_start = time.perf_counter()

    user_message = state["user_message"].strip()
    query = user_message.lower()
    logger.info("Supervisor received query")

    messages = state.get("messages", [])
    previous_messages = messages[:-1]

    has_history = len(previous_messages) > 0

    logger.info(
        "Supervisor started | conversation_history=%s",
        has_history
    )

    def matches_phrase(phrases):

        return any(
            re.search(
                r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
                query
            )
            for phrase in phrases
        )

    def route_to(agent_name, reason):

        logger.info(
            "Supervisor selected | agent=%s | reason=%s | duration=%.3fs",
            agent_name,
            reason,
            time.perf_counter() - node_start
        )

        return {
            "next_agent": agent_name,
            "clarification_required": False
        }

    # --------------------------------------------------
    # 1. DESTRUCTIVE REQUEST GUARD
    # --------------------------------------------------

    destructive_keywords = [
        "delete",
        "drop",
        "truncate",
        "update",
        "insert",
        "alter",
        "remove",
        "destroy",
    ]

    if any(
        re.search(
            r"\b" + re.escape(keyword) + r"\b",
            query
        )
        for keyword in destructive_keywords
    ):

        logger.warning(
            "Supervisor blocked destructive request | agent=unsupported"
        )

        return {
            "next_agent": "unsupported",
            "clarification_required": False
        }

    # --------------------------------------------------
    # 2. AMBIGUOUS REFERENCES WITHOUT HISTORY
    # --------------------------------------------------

    ambiguous_references = [
        "it",
        "its",
        "that",
        "this",
        "they",
        "them",
        "their",
        "the other one",
        "same product",
        "same region",
        "that product",
        "that region",
    ]

    has_ambiguous_reference = any(
        re.search(
            r"\b" + re.escape(reference) + r"\b",
            query
        )
        for reference in ambiguous_references
    )

    has_self_contained_product_revenue_reference = bool(
        re.search(
            r"\bwhich product\b.*\b(?:highest|lowest)\b.*\brevenue\b.*\bits revenue\b",
            query
        )
    )

    if (
        not has_history
        and has_ambiguous_reference
        and not has_self_contained_product_revenue_reference
    ):

        logger.warning(
            "Supervisor requires clarification | reason=ambiguous_reference_without_history"
        )

        return {
            "next_agent": "unsupported",
            "clarification_required": True
        }

    # --------------------------------------------------
    # 7. GEOGRAPHY DIMENSION ROUTING
    # --------------------------------------------------

    customer_state_requested = bool(
        re.search(
            r"\b(?:customer|customers|customer's|customers')\s+states?\b"
            r"|\bcustomer[- ]state\b",
            query
        )
    )

    warehouse_state_requested = bool(
        re.search(
            r"\bwarehouse\s+states?\b"
            r"|\bwarehouse[- ]state\b",
            query
        )
    )

    if customer_state_requested:
        return route_to(
            "sql_agent",
            "Customer-state sales dimension explicitly requested."
        )

    if warehouse_state_requested:
        return route_to(
            "sql_agent",
            "Warehouse-state sales dimension explicitly requested."
        )

    indian_state_pattern = (
        r"\b(?:andhra pradesh|arunachal pradesh|assam|bihar|"
        r"chhattisgarh|goa|gujarat|haryana|himachal pradesh|"
        r"jharkhand|karnataka|kerala|madhya pradesh|maharashtra|"
        r"manipur|meghalaya|mizoram|nagaland|odisha|punjab|"
        r"rajasthan|sikkim|tamil nadu|telangana|tripura|"
        r"uttar pradesh|uttarakhand|west bengal|delhi|"
        r"jammu and kashmir)\b"
    )

    ambiguous_geography_requested = bool(
        re.search(
            r"\b(?:region|regional|regions|state|states|province|provinces)\b",
            query
        )
        or re.search(indian_state_pattern, query)
        or re.search(
            r"\b(?:sales?|revenue|units?)\s+(?:in|for|from)\s+"
            r"(?:the\s+)?(?:north|south|east|west)\b"
            r"|\b(?:north|south|east|west)\s+region\b",
            query
        )
    )

    if ambiguous_geography_requested:
        clarification = (
            "The PostgreSQL sales data has two separate geographical "
            "dimensions: customer state and warehouse state. "
            "Which one should I use for this analysis?"
        )

        logger.info(
            "Supervisor requires geography clarification"
        )

        return {
            "next_agent": "unsupported",
            "clarification_required": True,
            "clarification_message": clarification
        }

    # 3. PARALLEL ANALYSIS
    # --------------------------------------------------

    parallel_phrases = [
        "parallel analysis",
        "combined analysis",
        "combined product and regional",
        "combined product and region",
        "product and regional breakdown",
        "product and region breakdown",
        "product-wise and region-wise",
        "cross-dimensional",
        "cross dimensional",
        "multi-dimensional",
        "multi dimensional",
        "comprehensive breakdown",
        "product and regional insights",
        "product and region insights",
        "across products and regions",
    ]

    if matches_phrase(parallel_phrases):

        return route_to(
            "parallel_analysis",
            "Combined multi-dimensional analysis requested."
        )

    # --------------------------------------------------
    # BOUNDED PLANNER: INDEPENDENT BUSINESS OBJECTIVES
    # --------------------------------------------------

    metric_calculation_patterns = [
        r"\b(?:calculate|compute|determine|work out)\b.{0,60}\b(?:total\s+)?(?:revenue|sales|units|average selling price|average unit price)\b",
        r"\b(?:total revenue|total sales|total units|average selling price|average unit price)\b"
    ]

    business_report_patterns = [
        r"\b(?:summari[sz]e|prepare|generate|create|provide)\b.{0,60}\b(?:report|performance|trends?|insights?|recommendations|executive summary)\b",
        r"\b(?:monthly|sales|business)\s+(?:performance|trend|insights?)\b",
        r"\b(?:executive summary|business insights|recommendations)\b",
        r"\b(?:analy[sz]e|review|assess|evaluate)\b.{0,60}\b(?:sales|business|performance|dataset)\b"
    ]

    has_metric_calculation = any(
        re.search(pattern, query)
        for pattern in metric_calculation_patterns
    )

    has_business_report_intent = any(
        re.search(pattern, query)
        for pattern in business_report_patterns
    )

    if has_metric_calculation and has_business_report_intent:

        return route_to(
            "planned_analysis",
            "Independent calculation and business reporting objectives detected."
        )

    # 4. SPECIFIC DATABASE QUESTIONS
    # --------------------------------------------------

    monthly_patterns = [
        r"\bmonthly\b",
        r"\bmonth[- ]by[- ]month\b",
        r"\beach month\b",
        r"\bper month\b",
    ]

    has_monthly_intent = any(
        re.search(pattern, query)
        for pattern in monthly_patterns
    )

    has_other_analytics_dimension = bool(
        re.search(
            r"\b(overall|executive|complete|full|dashboard|product|regional|region|combined|comprehensive)\b",
            query
        )
    )
    specific_sql_patterns = [

        # Specific product rankings
        r"\bwhich product\b.*\b(highest|lowest)\b.*\brevenue\b",
        r"\bwhich product\b.*\b(top|most|least)\b.*\brevenue\b",
        r"\b(highest|lowest)\s+revenue\s+product\b",
        r"\bproduct\b.*\b(highest|lowest)\s+revenue\b",

        # Specific regional rankings
        r"\bwhich region\b.*\b(highest|lowest)\b.*\brevenue\b",
        r"\bwhich region\b.*\b(top|most|least)\b.*\brevenue\b",
        r"\b(highest|lowest)\s+revenue\s+region\b",

        # Specific pricing questions
        r"\baverage selling price\b",
        r"\bavg selling price\b",
        r"\baverage unit price\b",
        r"\baverage price\b",

        # Specific calculations
        r"\bhow many\b.*\b(units|products|items)\b",
        r"\bhow many\b.*\bsold\b",
        r"\btotal units\b",
        r"\bmaximum revenue\b",
        r"\bminimum revenue\b",
    ]

    is_specific_sql_question = any(
        re.search(pattern, query)
        for pattern in specific_sql_patterns
    )

    logger.info("Routing decision | specific_sql=%s", is_specific_sql_question)

    if is_specific_sql_question and not (has_monthly_intent and not has_other_analytics_dimension):
        return route_to(
            "sql_agent",
            "Specific database ranking, pricing or calculation requested."
        )

    # --------------------------------------------------
    # MONTHLY-ONLY ANALYTICS REQUESTS
    # --------------------------------------------------

    if has_monthly_intent and not has_other_analytics_dimension:
        return route_to(
            "sales_analytics",
            "Monthly-only sales performance requested."
        )

    # --------------------------------------------------
    # 5. PARALLEL / GENERAL ANALYSIS
    # --------------------------------------------------

    analysis_patterns = [
        r"\banaly[sz]e\b.*\bsales?\b",
        r"\banaly[sz]e\b.*\bsales?\s+data\b",
        r"\bsales?\s+data\s+analysis\b",
        r"\banalysis\s+of\s+sales?\b",
        r"\bcomprehensive\s+analysis\b",
        r"\banaly[sz]e\b.*\boverall\b",
        r"\banaly[sz]e\b.*\bdataset\b",
        r"\banaly[sz]e\b.*\btransactions?\b",
    ]

    is_sales_analysis = any(
        re.search(pattern, query)
        for pattern in analysis_patterns
    )

    if is_sales_analysis:

        return route_to(
            "sales_analysis",
            "Natural-language analysis of sales records requested."
        )

    # --------------------------------------------------
    # 6. EXPLICIT SALES ANALYTICS REQUESTS
    # --------------------------------------------------

    analytics_phrases = [
        "sales summary",
        "sales dashboard",
        "business insights",
        "sales performance report",
        "overall performance",
        "overall sales",
        "overall sales performance",
        "business performance",
        "revenue summary",
        "sales overview",
        "product performance report",
        "regional performance report",
        "complete sales report",
        "full sales report",
        "executive summary",
    ]

    if matches_phrase(analytics_phrases):

        return route_to(
            "sales_analytics",
            "Overall sales analytics report requested."
        )



    # --------------------------------------------------
    # 8. ALL SALES TRANSACTIONS
    # --------------------------------------------------

    all_sales_phrases = [
        "all sales",
        "all transactions",
        "list all sales",
        "display all sales",
        "fetch all sales",
        "show all sales",
        "get all sales",
        "all sales records",
        "show me everything",
        "show me all transactions",
    ]

    if matches_phrase(all_sales_phrases):

        return route_to(
            "sales_analyst",
            "All sales transactions requested."
        )

    # --------------------------------------------------
    # 9. SPECIFIC SQL INTENT
    # --------------------------------------------------

    sql_keywords = [
        "highest",
        "lowest",
        "average",
        "avg",
        "maximum",
        "minimum",
        "top",
        "most",
        "least",
        "how many",
        "count",
        "calculate",
        "sum",
        "revenue",
        "selling price",
        "unit price",
        "quantity",
        "total units",
        "percentage",
        "compare",
        "comparison",
        "rank",
        "filter",
        "filtered",
        "specific",
        "matching",
        "between",
        "during",
    ]

    has_sql_intent = any(
        re.search(
            r"\b" + re.escape(keyword) + r"\b",
            query
        )
        for keyword in sql_keywords
    )

    if has_history and has_sql_intent:

        return route_to(
            "sql_agent",
            "Contextual follow-up requires a database query."
        )

    # --------------------------------------------------
    # 10. SALES DOMAIN VALIDATION
    # --------------------------------------------------

    sales_domain_keywords = [
        "sales",
        "sale",
        "transaction",
        "product",
        "revenue",
        "price",
        "selling",
        "units",
        "quantity",
        "region",
        "sold",
        "order",
        "profit",
        "dataset",
        "data",
    ]

    has_sales_context = any(
        re.search(
            r"\b" + re.escape(keyword) + r"\b",
            query
        )
        for keyword in sales_domain_keywords
    )

    if not has_sales_context and not has_history:

        logger.info(
            "Supervisor rejected unrelated request | agent=unsupported"
        )

        return {
            "next_agent": "unsupported",
            "clarification_required": False
        }

    # --------------------------------------------------
    # 11. LLM-BASED SUPERVISOR
    # --------------------------------------------------

    logger.info("Supervisor using LLM-based routing")

    chat_history = build_chat_history(
        previous_messages,
        limit=6
    )

    prompt = f"""
You are the supervisor of a multi-agent sales analytics system.

Choose exactly one agent to handle the user's request.

AVAILABLE AGENTS:

1. sales_analyst
   Fetches all sales transactions.

2. sql_agent
   Handles specific questions, calculations, comparisons,
   rankings, pricing and database queries.

3. sales_analysis
   Performs natural-language analysis of raw sales records.

4. sales_analytics
   Retrieves aggregated sales KPIs, overall performance,
   monthly trends, product performance, regional performance
   and business insights.

5. parallel_analysis
   Performs comprehensive multi-dimensional analysis.

6. unsupported
   Handles requests unrelated to sales analytics.

ROUTING RULES:

- Specific product questions go to sql_agent.
- Explicit customer-state or warehouse-state questions go to sql_agent.
- Ask for clarification when a geographical request does not identify
  customer state or warehouse state.
- Never assume that a generic region means customer state or warehouse state.
- Average selling price questions go to sql_agent.
- Units sold questions go to sql_agent.
- Specific calculations and comparisons go to sql_agent.
- Contextual follow-up questions requiring specific values go to sql_agent.
- Use sales_analytics ONLY for overall reports, dashboards,
  summaries, KPIs and broad business insights.
- Use sales_analysis for natural-language analysis of raw records.
- Use parallel_analysis for combined product and geographical analysis.
- Keep customer-state and warehouse-state findings separate.
- Use sales_analyst only for all transaction requests.
- Use unsupported for unrelated requests.

CONTEXT RULES:

- Resolve references such as it, its, that product and that region.
- Use previous assistant answers to identify the correct entity.
- Do not automatically assume the most recently mentioned entity
  if the user explicitly refers to an earlier entity.
- Do not confuse a specific question with a full report request.
- Never answer the user yourself.
- Never route destructive database requests to an execution agent.

PREVIOUS CONVERSATION:

{json.dumps(chat_history, ensure_ascii=False, default=str)}

CURRENT USER REQUEST:

{user_message}

Return only valid JSON:

{{
    "next_agent": "agent_name",
    "reason": "short explanation"
}}
"""

    response = await generate_response(
        prompt,
        agent_name="supervisor"
    )

    result = parse_json_response(response)

    allowed_agents = {
        "sales_analyst",
        "sql_agent",
        "sales_analysis",
        "sales_analytics",
        "parallel_analysis",
        "unsupported",
    }

    next_agent = result.get("next_agent")

    if next_agent not in allowed_agents:

        logger.error(
            "Invalid supervisor route returned by LLM | route_type=%s",
            type(next_agent).__name__
        )

        if has_sales_context or has_history:
            next_agent = "sql_agent"
        else:
            next_agent = "unsupported"

    logger.info(
        "Supervisor selected | routing_type=llm | agent=%s | reason=%s | duration=%.3fs",
        next_agent,
        result.get("reason", "Not provided"),
        time.perf_counter() - node_start
    )

    return {
        "next_agent": next_agent,
        "clarification_required": False
    }


# --------------------------------------------------
# SALES ANALYST NODE
# --------------------------------------------------

async def sales_analyst_node(state: AgentState):
    """Retrieve one bounded page of PostgreSQL order-item sales records."""
    logger.info("Sales analyst agent started")

    sales_data = await call_mcp_tool("fetch_order_sales")

    if not isinstance(sales_data, list):
        raise RuntimeError("Order-sales tool returned invalid data.")

    logger.info(
        "Sales analyst completed | returned_order_items=%s | page_limit=1000",
        len(sales_data)
    )

    return {
        "tool_result": sales_data
    }



# --------------------------------------------------
# REGION ANALYST NODE
# --------------------------------------------------


# --------------------------------------------------
# SQL AGENT NODE
# --------------------------------------------------

async def sql_agent_node(state: AgentState):

    node_start = time.perf_counter()

    logger.info("SQL agent started")

    messages = state.get("messages", [])
    previous_messages = messages[:-1]

    chat_history = build_chat_history(
        previous_messages,
        limit=4
    )

    sql_question = state["user_message"]
    dimension_answer = re.sub(
        r"^use\s+",
        "",
        sql_question.strip().lower()
    ).strip(" .")

    dimension_aliases = {
        "customer state": "customer state",
        "customer states": "customer state",
        "warehouse state": "warehouse state",
        "warehouse states": "warehouse state",
    }

    selected_dimension = dimension_aliases.get(dimension_answer)

    def message_text(message):
        content = getattr(message, "content", "")
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict)
            )
        if isinstance(content, str):
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict):
                    content = parsed.get("answer", content)
                elif isinstance(parsed, list):
                    content = " ".join(
                        part.get("text", "")
                        for part in parsed
                        if isinstance(part, dict)
                    )
            except (TypeError, ValueError):
                pass
        return str(content).strip()

    if selected_dimension and previous_messages:
        last_previous = previous_messages[-1]
        clarification_text = message_text(last_previous).lower()

        is_geography_clarification = (
            getattr(last_previous, "type", None) == "ai"
            and "two separate geographical dimensions" in clarification_text
            and "customer state" in clarification_text
            and "warehouse state" in clarification_text
        )

        if is_geography_clarification:
            original_request = None
            for message in reversed(previous_messages[:-1]):
                if getattr(message, "type", None) == "human":
                    original_request = message_text(message)
                    break

            if original_request:
                sql_question = (
                    f"Original request: {original_request}\n"
                    f"Geographical dimension: {selected_dimension}. "
                    "Answer only the original request and preserve its "
                    "requested entities, comparison, and scope. Do not "
                    "expand it into a full state-wise report unless the "
                    "original request asks for one."
                )

    result = await run_sql_agent(
        sql_question,
        chat_history
    )

    logger.info(
        "SQL agent completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": result
    }


async def sales_analysis_node(state: AgentState):
    """Analyze SQL-aggregated PostgreSQL sales data."""
    node_start = time.perf_counter()
    logger.info("Sales analysis agent started")

    overall_result, product_result = await asyncio.gather(
        call_mcp_tool(
            "execute_business_query",
            arguments={
                "query": """
                    SELECT
                        COUNT(*) AS total_order_items,
                        COUNT(DISTINCT order_id) AS total_orders,
                        COALESCE(SUM(quantity), 0) AS total_units,
                        COALESCE(SUM(line_total), 0) AS total_revenue,
                        COALESCE(
                            SUM(line_total) / NULLIF(SUM(quantity), 0),
                            0
                        ) AS average_revenue_per_unit
                    FROM public.order_items
                """
            }
        ),
        call_mcp_tool(
            "execute_business_query",
            arguments={
                "query": """
                    SELECT
                        p.name AS product,
                        SUM(oi.quantity) AS units_sold,
                        SUM(oi.line_total) AS total_revenue
                    FROM public.order_items AS oi
                    JOIN public.products AS p
                        ON p.id = oi.product_id
                    GROUP BY p.id, p.name
                    ORDER BY total_revenue DESC, p.name ASC
                """
            }
        )
    )

    def extract_rows(result, source_name):
        if (
            not isinstance(result, dict)
            or result.get("status") != "ok"
            or not isinstance(result.get("rows"), list)
        ):
            raise RuntimeError(
                f"PostgreSQL {source_name} query returned invalid data."
            )
        return result["rows"]

    overall_rows = extract_rows(overall_result, "overall totals")
    product_rows = extract_rows(product_result, "product totals")

    if len(overall_rows) != 1:
        raise RuntimeError("PostgreSQL overall totals returned invalid data.")

    totals = overall_rows[0]
    calculations = {
        "total_records": totals.get("total_order_items", 0),
        "total_order_items": totals.get("total_order_items", 0),
        "total_orders": totals.get("total_orders", 0),
        "total_units": totals.get("total_units", 0),
        "total_revenue": totals.get("total_revenue", 0),
        "average_revenue_per_unit": totals.get(
            "average_revenue_per_unit", 0
        )
    }

    prompt = f"""
You are an AI Sales Analyst.

Analyze the SQL-verified PostgreSQL business aggregates.

USER QUESTION:
{state["user_message"]}

OVERALL SALES TOTALS:
{json.dumps(calculations, ensure_ascii=False)}

PRODUCT PERFORMANCE:
{json.dumps(product_rows, ensure_ascii=False)}

STRICT RULES:
- SQL results are the source of truth for all numerical values.
- Revenue is SUM(order_items.line_total), not quantity multiplied by unit_price.
- total_order_items and total_orders are different measures.
- Do not treat order-item counts as order counts.
- Do not invent figures, dates, years or trends.
- Do not invent costs, profits or profit margins.
- Monetary values are in INR.
- Do not recalculate or alter the supplied totals.
- Return valid JSON only.

FORMAT:
{{
    "answer": "",
    "key_findings": [],
    "calculations": {{
        "total_records": 0,
        "total_order_items": 0,
        "total_orders": 0,
        "total_units": 0,
        "total_revenue": 0,
        "average_revenue_per_unit": 0
    }}
}}
"""

    llm_response = await generate_response(
        prompt,
        agent_name="sales_analysis"
    )

    try:
        analysis = parse_json_response(llm_response)
        if not isinstance(analysis, dict):
            raise ValueError("Sales analysis response must be a JSON object.")
    except (ValueError, TypeError):
        logger.warning(
            "Sales analysis returned invalid JSON | using raw LLM response"
        )
        analysis = {
            "answer": (
                llm_response
                if isinstance(llm_response, str)
                else "Sales analysis completed."
            ),
            "key_findings": []
        }

    analysis["calculations"] = calculations

    if isinstance(analysis.get("answer"), str):
        analysis["answer"] = format_currency_in_answer(
            analysis["answer"]
        )

    if isinstance(analysis.get("key_findings"), list):
        analysis["key_findings"] = [
            format_currency_in_answer(item)
            if isinstance(item, str)
            else item
            for item in analysis["key_findings"]
        ]

    logger.info(
        "Sales analysis agent completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": analysis
    }



# --------------------------------------------------
def _handle_parallel_source_results(source_results):

    source_names = (
        "product_sales",
        "customer_state_sales",
        "warehouse_state_sales",
        "overall_totals",
    )

    results = list(source_results)

    if len(results) != 4:
        raise RuntimeError("Unexpected number of parallel source results.")

    for index, source_name in enumerate(source_names):
        result = results[index]

        if isinstance(result, asyncio.CancelledError):
            raise result

        if isinstance(result, BaseException) and not isinstance(result, Exception):
            raise result

        if isinstance(result, Exception):
            logger.error(
                "Parallel source unavailable | source=%s error_type=%s",
                source_name,
                type(result).__name__,
            )

            if source_name == "overall_totals":
                raise RuntimeError(
                    "Required overall sales totals source is unavailable."
                ) from None

            results[index] = []

    def extract_rows(result, source_name):
        if isinstance(result, list):
            return result

        if isinstance(result, dict):
            if result.get("status") == "ok":
                rows = result.get("rows")
                if isinstance(rows, list):
                    return rows

            for key in ("data", "results"):
                rows = result.get(key)
                if isinstance(rows, list):
                    return rows

        logger.warning(
            "Parallel source returned invalid row data | source=%s",
            source_name,
        )
        return []

    product_sales = extract_rows(results[0], "product_sales")
    customer_state_sales = extract_rows(
        results[1], "customer_state_sales"
    )
    warehouse_state_sales = extract_rows(
        results[2], "warehouse_state_sales"
    )

    totals_result = results[3]

    if (
        not isinstance(totals_result, dict)
        or totals_result.get("status") != "ok"
        or not isinstance(totals_result.get("rows"), list)
        or not totals_result["rows"]
        or not isinstance(totals_result["rows"][0], dict)
    ):
        raise RuntimeError(
            "Required overall sales totals source returned invalid data."
        )

    totals = totals_result["rows"][0]

    return (
        product_sales,
        customer_state_sales,
        warehouse_state_sales,
        totals,
    )


async def parallel_analysis_node(state: AgentState):

    node_start = time.perf_counter()
    logger.info("Parallel PostgreSQL analysis started")

    product_query = """
        SELECT
            p.name AS product,
            SUM(oi.quantity) AS units_sold,
            SUM(oi.line_total) AS total_revenue,
            ROUND(
                100.0 * SUM(oi.line_total) /
                NULLIF(
                    (SELECT SUM(line_total) FROM public.order_items),
                    0
                ),
                2
            ) AS revenue_contribution_percent
        FROM public.order_items AS oi
        JOIN public.products AS p
            ON p.id = oi.product_id
        GROUP BY p.id, p.name
        ORDER BY total_revenue DESC, product ASC
    """

    totals_query = """
        SELECT
            COUNT(*) AS total_order_items,
            COUNT(DISTINCT order_id) AS total_orders,
            COALESCE(SUM(quantity), 0) AS total_units,
            COALESCE(SUM(line_total), 0) AS total_revenue,
            COALESCE(
                SUM(line_total) / NULLIF(SUM(quantity), 0),
                0
            ) AS average_revenue_per_unit
        FROM public.order_items
    """

    source_results = await asyncio.gather(
        call_mcp_tool(
            "execute_business_query",
            arguments={"query": product_query},
        ),
        call_mcp_tool("fetch_sales_by_customer_state"),
        call_mcp_tool("fetch_sales_by_warehouse_state"),
        call_mcp_tool(
            "execute_business_query",
            arguments={"query": totals_query},
        ),
        return_exceptions=True,
    )

    (
        product_sales,
        customer_state_sales,
        warehouse_state_sales,
        totals,
    ) = _handle_parallel_source_results(source_results)

    logger.info(
        "Parallel source collection completed | products=%s "
        "customer_states=%s warehouse_states=%s",
        len(product_sales),
        len(customer_state_sales),
        len(warehouse_state_sales),
    )

    def numeric(value):
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    top_product_data = (
        max(
            product_sales,
            key=lambda item: numeric(item.get("total_revenue")),
        )
        if product_sales else {}
    )

    highest_volume_product = (
        max(
            product_sales,
            key=lambda item: numeric(item.get("units_sold")),
        )
        if product_sales else {}
    )

    top_customer_state_data = (
        max(
            customer_state_sales,
            key=lambda item: numeric(item.get("total_revenue")),
        )
        if customer_state_sales else {}
    )

    highest_volume_customer_state = (
        max(
            customer_state_sales,
            key=lambda item: numeric(item.get("total_units")),
        )
        if customer_state_sales else {}
    )

    top_warehouse_state_data = (
        max(
            warehouse_state_sales,
            key=lambda item: numeric(item.get("total_revenue")),
        )
        if warehouse_state_sales else {}
    )

    highest_volume_warehouse_state = (
        max(
            warehouse_state_sales,
            key=lambda item: numeric(item.get("total_units")),
        )
        if warehouse_state_sales else {}
    )

    product_fallback = {
        "top_product": top_product_data.get("product", "Unknown"),
        "highest_volume_product": highest_volume_product.get(
            "product", "Unknown"
        ),
        "product_insights": [
            (
                f"{item.get('product', 'Unknown')} generated "
                f"INR {numeric(item.get('total_revenue')):,.2f} "
                f"from {item.get('units_sold', 0)} units, contributing "
                f"{item.get('revenue_contribution_percent', 0)}% "
                "of total revenue."
            )
            for item in product_sales
        ],
        "recommendations": (
            [
                (
                    f"Review the performance of "
                    f"{top_product_data.get('product', 'the leading product')} "
                    "to understand its revenue contribution."
                )
            ]
            if product_sales else []
        ),
    }

    geography_fallback = {
        "top_customer_state": top_customer_state_data.get(
            "state", "Unknown"
        ),
        "highest_volume_customer_state": highest_volume_customer_state.get(
            "state", "Unknown"
        ),
        "top_warehouse_state": top_warehouse_state_data.get(
            "state", "Unknown"
        ),
        "highest_volume_warehouse_state": highest_volume_warehouse_state.get(
            "state", "Unknown"
        ),
        "customer_state_insights": [
            (
                f"Customers in {item.get('state', 'Unknown')} generated "
                f"INR {numeric(item.get('total_revenue')):,.2f} "
                f"across {item.get('total_orders', 0)} orders "
                f"and {item.get('total_units', 0)} units."
            )
            for item in customer_state_sales
        ],
        "warehouse_state_insights": [
            (
                f"Warehouses in {item.get('state', 'Unknown')} fulfilled "
                f"orders associated with INR "
                f"{numeric(item.get('total_revenue')):,.2f} revenue "
                f"and {item.get('total_units', 0)} units."
            )
            for item in warehouse_state_sales
        ],
        "recommendations": [],
    }

    # --------------------------------------------------
    # PRODUCT ANALYST
    # --------------------------------------------------

    async def product_analyst():

        prompt = f"""
You are a Product Sales Analyst.

Analyze only the SQL-verified PostgreSQL product data.

PRODUCT DATA:
{json.dumps(product_sales, ensure_ascii=False)}

OVERALL TOTALS:
{json.dumps(totals, ensure_ascii=False)}

Rules:
- SQL values are the source of truth.
- Identify the highest revenue and highest volume products.
- Revenue is order_items.line_total.
- Do not invent figures, trends, or dates.
- Do not claim profit or profitability.
- Return valid JSON only.

Format:
{{
    "top_product": "",
    "highest_volume_product": "",
    "product_insights": [],
    "recommendations": []
}}
"""
        try:
            result = await generate_response(
                prompt,
                agent_name="product_analyst",
            )
            parsed = parse_json_response(result)
            if not isinstance(parsed, dict):
                raise ValueError("Invalid product analysis")
            return parsed

        except Exception as exc:
            logger.error(
                "Product analyst failed | using SQL fallback | error_type=%s",
                type(exc).__name__,
            )
            return product_fallback

    # --------------------------------------------------
    # CUSTOMER AND WAREHOUSE GEOGRAPHY ANALYST
    # --------------------------------------------------

    async def geography_analyst():

        prompt = f"""
You are a Business Geography Analyst.

Analyze these two independent PostgreSQL sales breakdowns.

CUSTOMER-STATE SALES:
{json.dumps(customer_state_sales, ensure_ascii=False)}

WAREHOUSE-STATE SALES:
{json.dumps(warehouse_state_sales, ensure_ascii=False)}

OVERALL TOTALS:
{json.dumps(totals, ensure_ascii=False)}

Rules:
- Customer-state sales describe the location of customers.
- Warehouse-state sales describe the location of order warehouses.
- Keep these dimensions separate.
- Never add or combine their revenue or order totals.
- Identify the leading state by revenue and units for each dimension.
- Use only supplied data.
- Do not invent figures, trends, or dates.
- Do not claim profit or profitability.
- Return valid JSON only.

Format:
{{
    "top_customer_state": "",
    "highest_volume_customer_state": "",
    "top_warehouse_state": "",
    "highest_volume_warehouse_state": "",
    "customer_state_insights": [],
    "warehouse_state_insights": [],
    "recommendations": []
}}
"""
        try:
            result = await generate_response(
                prompt,
                agent_name="geography_analyst",
            )
            parsed = parse_json_response(result)
            if not isinstance(parsed, dict):
                raise ValueError("Invalid geography analysis")
            return parsed

        except Exception as exc:
            logger.error(
                "Geography analyst failed | using SQL fallback | error_type=%s",
                type(exc).__name__,
            )
            return geography_fallback

    # --------------------------------------------------
    # SQL VALIDATION
    # --------------------------------------------------

    async def sql_analyst():
        return {
            "validated_totals": totals,
            "product_totals": product_sales,
            "customer_state_totals": customer_state_sales,
            "warehouse_state_totals": warehouse_state_sales,
        }

    product_findings, geography_findings, sql_findings = (
        await asyncio.gather(
            product_analyst(),
            geography_analyst(),
            sql_analyst(),
        )
    )

    logger.info("Parallel specialist analysis completed")

    synthesis_prompt = f"""
You are the Lead Business Analyst.

Combine these specialist findings into a concise business analysis.

PRODUCT ANALYST:
{json.dumps(product_findings, ensure_ascii=False)}

GEOGRAPHY ANALYST:
{json.dumps(geography_findings, ensure_ascii=False)}

SQL VALIDATION:
{json.dumps(sql_findings, ensure_ascii=False)}

Requirements:
- Summarize overall sales performance.
- Identify the best-performing product.
- Report customer-state and warehouse-state leaders separately.
- Never combine customer-state and warehouse-state totals.
- Use SQL as the source of truth for numerical values.
- total_records is a compatibility alias for total_order_items.
- Distinguish order-item count from distinct order count.
- Do not invent figures, trends, or dates.
- Do not claim profit or profitability.
- Use INR currency.
- Return valid JSON only.

Required JSON:
{{
    "overall_performance": "",
    "total_records": 0,
    "total_order_items": 0,
    "total_orders": 0,
    "total_units": 0,
    "total_revenue": 0,
    "average_revenue_per_unit": 0,
    "top_product": "",
    "top_customer_state": "",
    "top_warehouse_state": "",
    "insights": [],
    "recommendations": []
}}
"""

    try:
        final_result = await generate_response(
            synthesis_prompt,
            agent_name="final_synthesis",
        )
        final_analysis = parse_json_response(final_result)
        if not isinstance(final_analysis, dict):
            raise ValueError("Invalid final synthesis")
        logger.info("LLM final synthesis completed")

    except Exception as exc:
        logger.error(
            "Final synthesis failed | using deterministic fallback | "
            "error_type=%s",
            type(exc).__name__,
        )

        total_order_items = totals.get("total_order_items", 0) or 0
        total_orders = totals.get("total_orders", 0) or 0
        total_units = totals.get("total_units", 0) or 0
        total_revenue = totals.get("total_revenue", 0) or 0
        average_revenue = totals.get(
            "average_revenue_per_unit", 0
        ) or 0

        final_analysis = {
            "overall_performance": (
                f"The business recorded INR "
                f"{numeric(total_revenue):,.2f} in revenue across "
                f"{total_orders} orders and {total_order_items} "
                f"order items, representing {total_units} units. "
                f"Average revenue per unit was INR "
                f"{numeric(average_revenue):,.2f}."
            ),
            "total_records": total_order_items,
            "total_order_items": total_order_items,
            "total_orders": total_orders,
            "total_units": total_units,
            "total_revenue": total_revenue,
            "average_revenue_per_unit": average_revenue,
            "top_product": top_product_data.get("product", "Unknown"),
            "top_customer_state": top_customer_state_data.get(
                "state", "Unknown"
            ),
            "top_warehouse_state": top_warehouse_state_data.get(
                "state", "Unknown"
            ),
            "insights": (
                product_findings.get("product_insights", [])
                + geography_findings.get("customer_state_insights", [])
                + geography_findings.get("warehouse_state_insights", [])
            ),
            "recommendations": (
                product_findings.get("recommendations", [])
                + geography_findings.get("recommendations", [])
            ),
        }

    # SQL-derived totals and leaders always override LLM-generated values.
    total_order_items = totals.get("total_order_items")
    total_orders = totals.get("total_orders")

    final_analysis.update({
        "total_records": total_order_items,
        "total_order_items": total_order_items,
        "total_orders": total_orders,
        "total_units": totals.get("total_units"),
        "total_revenue": totals.get("total_revenue"),
        "average_revenue_per_unit": totals.get(
            "average_revenue_per_unit"
        ),
        "top_product": top_product_data.get("product", "Unknown"),
        "top_customer_state": top_customer_state_data.get(
            "state", "Unknown"
        ),
        "top_warehouse_state": top_warehouse_state_data.get(
            "state", "Unknown"
        ),
    })

    if isinstance(final_analysis.get("overall_performance"), str):
        final_analysis["overall_performance"] = (
            format_currency_in_answer(
                final_analysis["overall_performance"]
            )
        )

    for field in ("insights", "recommendations"):
        if isinstance(final_analysis.get(field), list):
            final_analysis[field] = [
                format_currency_in_answer(item)
                if isinstance(item, str)
                else item
                for item in final_analysis[field]
            ]

    logger.info(
        "Parallel PostgreSQL analysis completed | duration=%.3fs",
        time.perf_counter() - node_start,
    )

    return {"tool_result": final_analysis}



# --------------------------------------------------
# RESPONSE NODE Ã¢â‚¬â€ STANDARDIZED API RESPONSE
# --------------------------------------------------


# --------------------------------------------------
# BOUNDED PLANNED ANALYSIS
# --------------------------------------------------

PLANNED_AGENT_NODES = {
    "sales_analyst": sales_analyst_node,
    "sales_analysis": sales_analysis_node,
    "sales_analytics": sales_analytics_node,
    "sql_agent": sql_agent_node,
}


def validate_planned_tasks(plan: dict) -> list[dict]:

    if not isinstance(plan, dict):
        raise ValueError("Planner output must be a JSON object.")

    tasks = plan.get("tasks")

    if not isinstance(tasks, list) or not 2 <= len(tasks) <= 3:
        raise ValueError("A plan must contain between 2 and 3 tasks.")

    validated_tasks = []
    seen_tasks = set()

    for task in tasks:

        if not isinstance(task, dict):
            raise ValueError("Every planned task must be an object.")

        agent = task.get("agent")
        question = task.get("question")
        expected_result = task.get("expected_result")

        if not isinstance(agent, str) or agent not in PLANNED_AGENT_NODES:
            raise ValueError("Planner selected an unsupported agent.")

        if (
            not isinstance(question, str)
            or not question.strip()
            or len(question) > 1000
        ):
            raise ValueError("Task question must contain 1-1000 characters.")

        if (
            not isinstance(expected_result, str)
            or not expected_result.strip()
            or len(expected_result) > 500
        ):
            raise ValueError("Expected result must contain 1-500 characters.")

        normalized_question = " ".join(question.lower().split())

        task_identity = (agent, normalized_question)

        if task_identity in seen_tasks:
            raise ValueError("Duplicate planned tasks are not allowed.")

        seen_tasks.add(task_identity)

        validated_tasks.append({
            "agent": agent,
            "question": question.strip(),
            "expected_result": expected_result.strip()
        })

    return validated_tasks


async def planned_analysis_node(state: AgentState):

    user_message = state["user_message"].strip()

    logger.info(
        "Planned analysis started | message_length=%s",
        len(user_message)
    )

    previous_messages = state.get("messages", [])[:-1]

    chat_history = build_chat_history(
        previous_messages,
        limit=4
    )

    planner_prompt = f"""
You are a bounded task planner for a business sales analytics system.

Your job is to decompose a genuinely compound business request into
independent analytical tasks.

USER REQUEST:
{user_message}

CONVERSATION HISTORY:
{chat_history}

AVAILABLE SPECIALISTS:

1. sales_analyst
   Retrieves all sales transactions.

2. sales_analysis
   Performs natural-language analysis of sales records.

3. sales_analytics
   Produces aggregated sales KPIs, monthly trends and business reports.

4. sql_agent
   Answers specific database questions, calculations, comparisons,
   rankings and filtered queries.

RULES:

- Return between 2 and 3 independent tasks.
- Use only the four exact agent names listed above.
- Each task must have a focused, independently answerable question.
- Each task must specify its expected_result.
- Use sql_agent for precise numerical calculations and rankings.
- Use sales_analytics for broader business reporting.
- Do not create tasks that repeat the same analytical objective.
- Do not invent data, columns, metrics or business facts.
- Do not select an agent for a capability it does not have.
- Do not return explanations outside the JSON object.

REQUIRED JSON FORMAT:

{{
  "tasks": [
    {{
      "agent": "sql_agent",
      "question": "Specific analytical question",
      "expected_result": "Expected information"
    }},
    {{
      "agent": "sales_analytics",
      "question": "Business reporting question",
      "expected_result": "Expected information"
    }}
  ]
}}
"""

    try:

        planner_response = await generate_response(
            planner_prompt,
            system_instruction=(
                "You are a strict task planner. "
                "Return valid JSON only and follow the task constraints."
            ),
            json_mode=True,
            agent_name="planner"
        )

        parsed_plan = parse_json_response(planner_response)

        planned_tasks = validate_planned_tasks(parsed_plan)

    except asyncio.CancelledError:
        raise

    except Exception as exc:

        logger.error(
            "Planning failed | error_type=%s",
            type(exc).__name__
        )

        return {
            "planned_tasks": [],
            "task_results": [
                {
                    "agent": "planner",
                    "question": user_message,
                    "expected_result": "Create a valid analytical plan.",
                    "status": "failed",
                    "error_type": type(exc).__name__
                }
            ]
        }

    logger.info(
        "Planning completed | task_count=%s",
        len(planned_tasks)
    )

    task_results = []

    for index, task in enumerate(planned_tasks, start=1):

        agent = task["agent"]
        specialist_node = PLANNED_AGENT_NODES[agent]

        logger.info(
            "Planned task started | task=%s | agent=%s",
            index,
            agent
        )

        task_state = dict(state)

        task_state["user_message"] = task["question"]
        task_state["tool_result"] = None
        task_state["final_response"] = {}

        try:

            specialist_output = await specialist_node(task_state)

            if (
                not isinstance(specialist_output, dict)
                or "tool_result" not in specialist_output
                or specialist_output["tool_result"] is None
            ):
                raise TypeError(
                    "Specialist returned an invalid result structure."
                )

            task_results.append({
                "agent": agent,
                "question": task["question"],
                "expected_result": task["expected_result"],
                "status": "success",
                "result": specialist_output.get("tool_result")
            })

            logger.info(
                "Planned task completed | task=%s | agent=%s",
                index,
                agent
            )

        except asyncio.CancelledError:
            raise

        except Exception as exc:

            logger.error(
                "Planned task failed | task=%s | agent=%s | error_type=%s",
                index,
                agent,
                type(exc).__name__
            )

            task_results.append({
                "agent": agent,
                "question": task["question"],
                "expected_result": task["expected_result"],
                "status": "failed",
                "error_type": type(exc).__name__
            })

    successful_tasks = sum(
        result["status"] == "success"
        for result in task_results
    )

    logger.info(
        "Planned analysis execution completed | total=%s | successful=%s | failed=%s",
        len(task_results),
        successful_tasks,
        len(task_results) - successful_tasks
    )

    return {
        "planned_tasks": planned_tasks,
        "task_results": task_results
    }

def response_node(state: AgentState):

    result = state.get("tool_result")
    agent = state.get("next_agent", "unknown")

    logger.info(
        "Building standardized response | agent=%s",
        agent
    )

    if agent == "planned_analysis":

        task_results = state.get("task_results") or []

        successful_tasks = sum(
            task.get("status") == "success"
            for task in task_results
        )

        failed_tasks = len(task_results) - successful_tasks

        if successful_tasks == len(task_results) and task_results:
            status_summary = "All planned tasks completed successfully."
        elif successful_tasks:
            status_summary = (
                f"Partially completed: {successful_tasks} of "
                f"{len(task_results)} planned tasks succeeded."
            )
        else:
            status_summary = (
                f"Planned analysis failed: none of the "
                f"{len(task_results)} tasks completed successfully."
            )

        answer_parts = [
            status_summary,
            "",
            f"Successful tasks: {successful_tasks}",
            f"Failed tasks: {failed_tasks}",
            "",
            "Task Results:"
        ]

        for index, task in enumerate(task_results, start=1):

            task_agent = task.get("agent", "unknown")
            task_question = task.get("question", "No question provided.")
            task_status = task.get("status", "unknown")

            answer_parts.append(
                f"{index}. {task_agent} [{task_status.upper()}]"
            )
            answer_parts.append(f"   Question: {task_question}")

            if task_status == "success":
                task_result = task.get("result")

                answer_parts.append("   Findings:")

                if task_result is None:
                    answer_parts.append("   No result was returned.")
                else:
                    formatted_result = json.dumps(
                        task_result,
                        ensure_ascii=False,
                        indent=2,
                        default=str
                    )

                    if len(formatted_result) > 12000:
                        formatted_result = (
                            formatted_result[:12000]
                            + "\n... Result truncated. Full result is available in data.tasks."
                        )

                    answer_parts.extend(
                        "   " + line
                        for line in formatted_result.splitlines()
                    )

            elif task_status == "failed":
                answer_parts.append(
                    f"   Error type: {task.get('error_type', 'Unknown')}"
                )

        response = {
            "answer": "\n".join(answer_parts),
            "data": {
                "tasks": task_results
            },
            "metadata": {
                "agent": agent,
                "total_records": 0,
                "generated_sql": None,
                "successful_tasks": successful_tasks,
                "failed_tasks": failed_tasks
            }
        }

    elif not result:

        response = {
            "answer": "No sales data available.",
            "data": [],
            "metadata": {
                "agent": agent,
                "total_records": 0,
                "generated_sql": None
            }
        }

    else:

        if agent == "sales_analyst":

            sales_data = (
                result
                if isinstance(result, list)
                else []
            )

            page_size = 1000
            returned_records = len(sales_data)
            has_more = returned_records == page_size

            answer = (
                f"Retrieved {returned_records} order-item records "
                f"in one page."
            )

            if has_more:
                answer += (
                    " This page reached the 1,000-record limit; "
                    "additional records may exist."
                )

            data = sales_data
            total_records = returned_records
            generated_sql = None

        elif agent == "sql_agent":

            answer = result.get(
                "answer",
                "SQL query executed successfully."
            )

            data = result.get("data", [])

            total_records = result.get(
                "total_records",
                len(data) if isinstance(data, list) else 0
            )

            generated_sql = result.get("generated_sql")

        elif agent == "sales_analytics":

            analytics_data = result.get("analytics_data", {})
            business_analysis = result.get("business_analysis", {})
            report_type = result.get("report_type", "overall")

            key_findings = business_analysis.get("key_findings", [])
            risks = business_analysis.get("risks", [])
            recommendations = business_analysis.get("recommendations", [])

            executive_summary = business_analysis.get(
                "executive_summary",
                "Sales analytics completed."
            )

            if report_type == "monthly":

                monthly_rows = analytics_data.get(
                    "monthly_performance", []
                )

                answer_parts = [
                    executive_summary,
                    "",
                    "Monthly Performance:"
                ]

                for row in monthly_rows:
                    month = row.get("month", "Unknown")
                    revenue = float(row.get("revenue", 0) or 0)
                    units = int(row.get("units_sold", 0) or 0)
                    transactions = int(
                        row.get("total_transactions", 0) or 0
                    )

                    answer_parts.append(
                        f"- {month}: INR {revenue:,.2f} revenue"
                        f" | {units} units sold"
                        f" | {transactions} transactions"
                    )

                if key_findings:
                    answer_parts.extend(["", "Key Findings:"])

                    high_low_findings = [
                        finding
                        for finding in key_findings
                        if not (
                            finding.startswith("Revenue change from")
                            or finding.startswith("Unit sales change from")
                            or finding.startswith("Average transaction value change from")
                        )
                    ]

                    answer_parts.extend(
                        f"- {finding}" for finding in high_low_findings
                    )

                if len(monthly_rows) > 1:
                    month_names = {
                        "01": "Jan", "02": "Feb", "03": "Mar",
                        "04": "Apr", "05": "May", "06": "Jun",
                        "07": "Jul", "08": "Aug", "09": "Sep",
                        "10": "Oct", "11": "Nov", "12": "Dec",
                    }

                    answer_parts.extend([
                        "",
                        "Month-over-Month Comparison:",
                        "Comparison | Revenue growth | Units growth | ATV growth",
                        "--- | ---: | ---: | ---:",
                    ])

                    for previous_month, latest_month in zip(
                        monthly_rows,
                        monthly_rows[1:]
                    ):
                        previous_revenue = float(
                            previous_month.get("revenue", 0) or 0
                        )
                        latest_revenue = float(
                            latest_month.get("revenue", 0) or 0
                        )
                        previous_units = float(
                            previous_month.get("units_sold", 0) or 0
                        )
                        latest_units = float(
                            latest_month.get("units_sold", 0) or 0
                        )
                        previous_atv = float(
                            previous_month.get("average_transaction_value", 0) or 0
                        )
                        latest_atv = float(
                            latest_month.get("average_transaction_value", 0) or 0
                        )

                        def format_growth(current, previous):
                            if previous == 0:
                                return "N/A"
                            return f"{((current - previous) / previous) * 100:+.2f}%"

                        previous_label = month_names.get(
                            str(previous_month.get("month", ""))[-2:],
                            str(previous_month.get("month", "Unknown"))
                        )
                        latest_label = month_names.get(
                            str(latest_month.get("month", ""))[-2:],
                            str(latest_month.get("month", "Unknown"))
                        )

                        answer_parts.append(
                            f"{previous_label} â†’ {latest_label} | "
                            f"{format_growth(latest_revenue, previous_revenue)} | "
                            f"{format_growth(latest_units, previous_units)} | "
                            f"{format_growth(latest_atv, previous_atv)}"
                        )

                if risks:
                    answer_parts.extend(["", "Business Risks:"])
                    answer_parts.extend(
                        f"- {risk}" for risk in risks
                    )

                if recommendations:
                    answer_parts.extend(["", "Recommendations:"])
                    answer_parts.extend(
                        f"- {item}" for item in recommendations
                    )

                answer = "\n".join(answer_parts)
                data = monthly_rows
                total_records = len(monthly_rows)

            else:

                overall = analytics_data.get("overall", {})

                total_revenue = overall.get("total_revenue", 0) or 0
                total_transactions = overall.get("total_transactions", 0) or 0
                total_units = overall.get("total_units_sold", 0) or 0

                answer_parts = [
                    executive_summary,
                    "",
                    (
                        f"Total revenue: INR {total_revenue:,.2f}"
                        f" | Transactions: {total_transactions}"
                        f" | Units sold: {total_units}"
                    )
                ]

                if key_findings:
                    answer_parts.extend(["", "Key Findings:"])
                    answer_parts.extend(
                        f"- {finding}" for finding in key_findings
                    )

                if risks:
                    answer_parts.extend(["", "Business Risks:"])
                    answer_parts.extend(
                        f"- {risk}" for risk in risks
                    )

                if recommendations:
                    answer_parts.extend(["", "Recommendations:"])
                    answer_parts.extend(
                        f"- {item}" for item in recommendations
                    )

                answer = "\n".join(answer_parts)

                data = {
                    **analytics_data,
                    "business_analysis": business_analysis
                }

                total_records = total_transactions

            generated_sql = None
        elif agent == "sales_analysis":

            answer = result.get(
                "answer",
                "Sales analysis completed."
            )

            data = result

            calculations = result.get("calculations", {})

            total_records = calculations.get(
                "total_order_items",
                calculations.get("total_records", 0)
            )

            generated_sql = None

        elif agent == "parallel_analysis":

            answer = result.get(
                "overall_performance",
                "Multi-agent analysis completed."
            )

            data = result
            total_records = result.get("total_records", 0)
            generated_sql = None

        else:

            answer = "Request processed successfully."

            data = result

            total_records = (
                len(data) if isinstance(data, list) else 0
            )

            generated_sql = None

        metadata = {
            "agent": agent,
            "total_records": total_records,
            "generated_sql": generated_sql
        }

        if agent == "sales_analyst":
            metadata.update({
                "page_size": 1000,
                "has_more": len(data) == 1000
            })

        elif agent == "sales_analysis":
            calculations = result.get("calculations", {})
            metadata.update({
                "total_order_items": calculations.get(
                    "total_order_items",
                    calculations.get("total_records", 0)
                ),
                "total_orders": calculations.get("total_orders", 0)
            })

        response = {
            "answer": answer,
            "data": data,
            "metadata": metadata
        }

    logger.info(
        "Standardized response created | agent=%s | total_records=%s",
        agent,
        response.get("metadata", {}).get("total_records", 0)
    )

    return {
        "final_response": response,
        "messages": [
            AIMessage(
                content=json.dumps(
                    response,
                    ensure_ascii=False,
                    default=str
                )
            )
        ]
    }


# --------------------------------------------------
# UNSUPPORTED NODE
# --------------------------------------------------

async def unsupported_node(state: AgentState):

    clarification_required = state.get(
        "clarification_required",
        False
    )

    if clarification_required:

        answer = state.get("clarification_message") or (
            "Please clarify whether you mean customer state "
            "or warehouse state."
        )

        agent = "clarification"

        logger.info(
            "Clarification response generated"
        )

    else:

        answer = (
            "I can currently answer questions about sales, "
            "revenue, products, customer states and warehouse states. "
            "Please ask me a sales-related question."
        )

        agent = "unsupported"

        logger.info(
            "Unsupported request response generated"
        )

    response = {
        "answer": answer,
        "data": None,
        "metadata": {
            "agent": agent,
            "total_records": 0,
            "generated_sql": None
        }
    }

    return {
        "tool_result": response,
        "final_response": response,
        "messages": [
            AIMessage(
                content=json.dumps(
                    response,
                    ensure_ascii=False
                )
            )
        ]
    }
