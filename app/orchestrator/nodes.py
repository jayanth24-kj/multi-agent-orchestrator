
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

async def call_mcp_tool(
    tool_name: str,
    arguments: dict | None = None
):

    tool_start = time.perf_counter()

    logger.info(
        "MCP tool started | tool=%s",
        tool_name
    )

    try:

        async with stdio_client(server_params) as (read, write):

            async with ClientSession(read, write) as session:

                await session.initialize()

                result = await session.call_tool(
                    tool_name,
                    arguments=arguments or {}
                )

                if result.isError:
                    raise RuntimeError(
                        f"MCP tool execution failed: {tool_name}"
                    )

                parsed_results = []

                for item in result.content:

                    if hasattr(item, "text"):

                        try:
                            parsed_results.append(
                                json.loads(item.text)
                            )

                        except json.JSONDecodeError:
                            parsed_results.append(item.text)

                if not parsed_results:
                    raise RuntimeError(
                        f"MCP tool returned an empty response: {tool_name}"
                    )

                if len(parsed_results) == 1:
                    tool_result = parsed_results[0]
                else:
                    tool_result = parsed_results

                duration = time.perf_counter() - tool_start

                logger.info(
                    "MCP tool completed | tool=%s | duration=%.3fs",
                    tool_name,
                    duration
                )

                return tool_result

    except Exception as exc:

        duration = time.perf_counter() - tool_start

        logger.exception(
            "MCP tool failed | tool=%s | duration=%.3fs",
            tool_name,
            duration
        )

        raise RuntimeError(
            f"Unable to execute MCP tool '{tool_name}'."
        ) from exc


# --------------------------------------------------
# SALES ANALYTICS NODE
# --------------------------------------------------

async def sales_analytics_node(state: AgentState):

    node_start = time.perf_counter()

    logger.info("Sales analytics agent started")

    analytics_data = await asyncio.to_thread(
        get_sales_summary
    )

    prompt = f"""
Analyze the following sales analytics data.

SALES ANALYTICS DATA:
{json.dumps(analytics_data, indent=2, default=str)}

Your tasks:

1. Write an executive summary of overall sales performance.
2. Identify important product performance findings.
3. Identify important regional performance findings.
4. Explain monthly revenue trends.
5. Identify potential business risks or areas needing attention.
6. Provide practical business recommendations.

STRICT RULES:
- Use only the supplied analytics data.
- Never invent revenue, quantities, percentages, or trends.
- Do not assume growth or decline without comparing actual values.
- If data is insufficient, explicitly mention it.
- Keep explanations clear and business-oriented.
- All monetary values must be expressed in INR.
- Never use $, USD, or any other currency symbol.
- Preserve the exact numerical values from the supplied data.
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

    try:

        response = await generate_response(
            prompt=prompt,
            system_instruction=system_instruction,
            json_mode=True,
            agent_name="sales_analytics"
        )

        business_analysis = parse_json_response(response)

    except Exception:

        logger.exception(
            "Sales analytics LLM analysis failed"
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

    logger.info(
        "Sales analytics agent completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": {
            "analytics_data": analytics_data,
            "business_analysis": business_analysis
        }
    }


# --------------------------------------------------
# SUPERVISOR NODE
# --------------------------------------------------

async def supervisor_node(state: AgentState):

    node_start = time.perf_counter()

    user_message = state["user_message"].strip()
    query = user_message.lower()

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

    if not has_history and has_ambiguous_reference:

        logger.warning(
            "Supervisor requires clarification | reason=ambiguous_reference_without_history"
        )

        return {
            "next_agent": "unsupported",
            "clarification_required": True
        }

    # --------------------------------------------------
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
    # 4. SPECIFIC DATABASE QUESTIONS
    # --------------------------------------------------

    specific_sql_patterns = [

        r"\bwhich product\b.*\b(highest|lowest)\b.*\brevenue\b",
        r"\bwhich product\b.*\b(top|most|least)\b.*\brevenue\b",
        r"\b(highest|lowest)\s+revenue\s+product\b",
        r"\bproduct\b.*\b(highest|lowest)\s+revenue\b",

        r"\bwhich region\b.*\b(highest|lowest)\b.*\brevenue\b",
        r"\bwhich region\b.*\b(top|most|least)\b.*\brevenue\b",
        r"\b(highest|lowest)\s+revenue\s+region\b",

        r"\baverage selling price\b",
        r"\bavg selling price\b",
        r"\baverage unit price\b",
        r"\baverage price\b",

        r"\bhow many\b.*\b(units|products|items)\b",
        r"\bhow many\b.*\bsold\b",
        r"\bunits sold\b",

        r"\btotal revenue\b",
        r"\btotal sales\b",
        r"\bhighest revenue\b",
        r"\blowest revenue\b",
        r"\bmaximum revenue\b",
        r"\bminimum revenue\b",
    ]

    is_specific_sql_question = any(
        re.search(pattern, query)
        for pattern in specific_sql_patterns
    )

    if is_specific_sql_question:

        return route_to(
            "sql_agent",
            "Specific database ranking, pricing or calculation requested."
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
        "monthly sales",
        "monthly revenue",
        "monthly trends",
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
    # 7. REGION ANALYSIS
    # --------------------------------------------------

    region_phrases = [
        "sales by region",
        "sale by region",
        "by region",
        "per region",
        "region-wise sales",
        "regional sales",
        "grouped by region",
        "sales grouped by region",
        "revenue by region",
    ]

    if matches_phrase(region_phrases):

        return route_to(
            "region_analyst",
            "Regional sales breakdown requested."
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

2. region_analyst
   Fetches sales grouped by region.

3. sql_agent
   Handles specific questions, calculations, comparisons,
   rankings, pricing and database queries.

4. sales_analysis
   Performs natural-language analysis of raw sales records.

5. sales_analytics
   Retrieves aggregated sales KPIs, overall performance,
   monthly trends, product performance, regional performance
   and business insights.

6. parallel_analysis
   Performs comprehensive multi-dimensional analysis.

7. unsupported
   Handles requests unrelated to sales analytics.

ROUTING RULES:

- Specific product questions go to sql_agent.
- Specific regional ranking questions go to sql_agent.
- Average selling price questions go to sql_agent.
- Units sold questions go to sql_agent.
- Specific calculations and comparisons go to sql_agent.
- Contextual follow-up questions requiring specific values go to sql_agent.
- Use sales_analytics ONLY for overall reports, dashboards,
  summaries, KPIs and broad business insights.
- Use sales_analysis for natural-language analysis of raw records.
- Use parallel_analysis for combined product and regional analysis.
- Use sales_analyst only for all transaction requests.
- Use region_analyst for grouped regional data.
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
        "region_analyst",
        "sql_agent",
        "sales_analysis",
        "sales_analytics",
        "parallel_analysis",
        "unsupported",
    }

    next_agent = result.get("next_agent")

    if next_agent not in allowed_agents:

        logger.error(
            "Invalid supervisor route returned by LLM: %s",
            next_agent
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

    logger.info("Sales analyst agent started")

    sales_data = await call_mcp_tool("fetch_all_sales")

    logger.info("Sales analyst agent completed")

    return {
        "tool_result": sales_data
    }


# --------------------------------------------------
# REGION ANALYST NODE
# --------------------------------------------------

async def region_analyst_node(state: AgentState):

    logger.info("Region analyst agent started")

    regional_data = await call_mcp_tool(
        "fetch_sales_by_region"
    )

    logger.info("Region analyst agent completed")

    return {
        "tool_result": regional_data
    }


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

    result = await run_sql_agent(
        state["user_message"],
        chat_history
    )

    logger.info(
        "SQL agent completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": result
    }


# --------------------------------------------------
# SALES ANALYSIS NODE
# --------------------------------------------------

async def sales_analysis_node(state: AgentState):

    node_start = time.perf_counter()

    logger.info("Sales analysis agent started")

    sales_data = await call_mcp_tool("fetch_all_sales")

    prompt = f"""
You are an AI Sales Analyst.

Analyze the supplied sales records.

USER QUESTION:
{state["user_message"]}

SALES DATA:
{json.dumps(sales_data, ensure_ascii=False)}

STRICT RULES:
- Use only supplied records.
- Revenue = quantity * unit_price.
- Do not invent dates, years or trends.
- Do not invent costs, profits or profit margins.
- Cost and profit data are unavailable.
- Revenue per unit is not profit margin.
- Calculate totals from the records.
- Monetary values are in INR.
- Return valid JSON only.

FORMAT:
{{
    "answer": "",
    "key_findings": [],
    "calculations": {{
        "total_records": 0,
        "total_units": 0,
        "total_revenue": 0
    }}
}}
"""

    llm_response = await generate_response(
        prompt,
        agent_name="sales_analysis"
    )

    try:
        analysis = parse_json_response(llm_response)

    except (ValueError, TypeError):

        logger.warning(
            "Sales analysis returned invalid JSON | using raw LLM response"
        )

        analysis = {
            "answer": llm_response,
            "key_findings": [],
            "calculations": {}
        }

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
# PARALLEL MULTI-AGENT COLLABORATION
# --------------------------------------------------

async def parallel_analysis_node(state: AgentState):

    node_start = time.perf_counter()

    logger.info("Parallel analysis started")

    logger.info(
        "Collecting source data | agents=mcp_sales,mcp_region,sql_product,sql_totals"
    )

    all_sales, regional_sales, product_sales, overall_totals = await asyncio.gather(

        call_mcp_tool("fetch_all_sales"),

        call_mcp_tool("fetch_sales_by_region"),

        call_mcp_tool(
            "execute_sales_query",
            arguments={
                "query": """
                    SELECT
                        product,
                        SUM(quantity) AS units_sold,
                        SUM(quantity * unit_price) AS total_revenue,
                        ROUND(
                            SUM(quantity * unit_price) * 100.0 /
                            (SELECT SUM(quantity * unit_price) FROM sales),
                            2
                        ) AS revenue_contribution_percent
                    FROM sales
                    GROUP BY product
                    ORDER BY total_revenue DESC
                """
            }
        ),

        call_mcp_tool(
            "execute_sales_query",
            arguments={
                "query": """
                    SELECT
                        COUNT(*) AS total_records,
                        SUM(quantity) AS total_units,
                        SUM(quantity * unit_price) AS total_revenue,
                        ROUND(
                            SUM(quantity * unit_price) * 1.0 /
                            SUM(quantity),
                            2
                        ) AS average_revenue_per_unit
                    FROM sales
                """
            }
        )
    )

    logger.info("Parallel source data collection completed")

    totals = overall_totals

    if isinstance(totals, list) and totals:
        totals = totals[0]

    if not isinstance(totals, dict):
        totals = {}

    if isinstance(product_sales, dict):

        product_sales = product_sales.get(
            "data",
            product_sales.get("results", [])
        )

    if isinstance(regional_sales, dict):

        regional_sales = regional_sales.get(
            "data",
            regional_sales.get("results", [])
        )

    if not isinstance(product_sales, list):
        product_sales = []

    if not isinstance(regional_sales, list):
        regional_sales = []

    top_product_data = (
        max(
            product_sales,
            key=lambda item: item.get("total_revenue", 0)
        )
        if product_sales else {}
    )

    highest_volume_product = (
        max(
            product_sales,
            key=lambda item: item.get("units_sold", 0)
        )
        if product_sales else {}
    )

    product_fallback = {
        "top_product": top_product_data.get("product", "Unknown"),
        "highest_volume_product": highest_volume_product.get(
            "product", "Unknown"
        ),
        "product_insights": [
            (
                f"{item.get('product', 'Unknown')} generated "
                f"INR {item.get('total_revenue', 0):,.2f} "
                f"from {item.get('units_sold', 0)} units, "
                f"contributing "
                f"{item.get('revenue_contribution_percent', 0)}% "
                f"of total revenue."
            )
            for item in product_sales
        ],
        "recommendations": [
            (
                f"Review the sales performance of "
                f"{top_product_data.get('product', 'the leading product')} "
                "to understand the factors supporting its revenue contribution."
            )
        ] if product_sales else []
    }

    def get_region_revenue(item):

        return item.get(
            "total_revenue",
            item.get("revenue", 0)
        ) or 0

    def get_region_units(item):

        return item.get(
            "total_units",
            item.get(
                "units_sold",
                item.get("quantity", 0)
            )
        ) or 0

    top_region_data = (
        max(
            regional_sales,
            key=get_region_revenue
        )
        if regional_sales else {}
    )

    highest_volume_region = (
        max(
            regional_sales,
            key=get_region_units
        )
        if regional_sales else {}
    )

    region_fallback = {
        "top_region": top_region_data.get("region", "Unknown"),
        "highest_volume_region": highest_volume_region.get(
            "region", "Unknown"
        ),
        "regional_insights": [
            (
                f"{item.get('region', 'Unknown')} generated "
                f"INR {get_region_revenue(item):,.2f} "
                f"across {get_region_units(item)} units."
            )
            for item in regional_sales
        ],
        "recommendations": [
            (
                f"Review the sales performance of the "
                f"{top_region_data.get('region', 'leading')} region "
                "to identify practices that may be useful elsewhere."
            )
        ] if regional_sales else []
    }

    # --------------------------------------------------
    # PRODUCT ANALYST
    # --------------------------------------------------

    async def product_analyst():

        logger.info("Product analyst started")

        prompt = f"""
You are a Product Sales Analyst.

Analyze the following SQL-verified product data.

PRODUCT DATA:
{json.dumps(product_sales, ensure_ascii=False)}

OVERALL TOTALS:
{json.dumps(totals, ensure_ascii=False)}

Rules:
- SQL values are the source of truth.
- Identify the highest revenue and volume products.
- Do not invent figures or trends.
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
                agent_name="product_analyst"
            )

            parsed = parse_json_response(result)

            if not isinstance(parsed, dict):
                raise ValueError("Invalid product analysis")

            logger.info("Product analyst completed")

            return parsed

        except Exception:

            logger.exception(
                "Product analyst LLM failed | using SQL-based fallback"
            )

            return product_fallback

    # --------------------------------------------------
    # REGIONAL ANALYST
    # --------------------------------------------------

    async def region_analyst():

        logger.info("Regional analyst started")

        prompt = f"""
You are a Regional Sales Analyst.

Analyze the SQL-verified regional sales data.

REGIONAL DATA:
{json.dumps(regional_sales, ensure_ascii=False)}

OVERALL TOTALS:
{json.dumps(totals, ensure_ascii=False)}

Rules:
- Identify the highest revenue and volume regions.
- Use only supplied data.
- Do not invent figures or trends.
- Do not claim profit or profitability.
- Return valid JSON only.

Format:
{{
    "top_region": "",
    "highest_volume_region": "",
    "regional_insights": [],
    "recommendations": []
}}
"""

        try:

            result = await generate_response(
                prompt,
                agent_name="region_analyst"
            )

            parsed = parse_json_response(result)

            if not isinstance(parsed, dict):
                raise ValueError("Invalid regional analysis")

            logger.info("Regional analyst completed")

            return parsed

        except Exception:

            logger.exception(
                "Regional analyst LLM failed | using SQL-based fallback"
            )

            return region_fallback

    # --------------------------------------------------
    # SQL ANALYST
    # --------------------------------------------------

    async def sql_analyst():

        logger.info("SQL analyst validation started")

        result = {
            "validated_totals": totals,
            "product_totals": product_sales,
            "regional_totals": regional_sales
        }

        logger.info("SQL analyst validation completed")

        return result

    # --------------------------------------------------
    # EXECUTE SPECIALISTS CONCURRENTLY
    # --------------------------------------------------

    logger.info("Executing specialist agents concurrently")

    product_findings, region_findings, sql_findings = await asyncio.gather(
        product_analyst(),
        region_analyst(),
        sql_analyst()
    )

    logger.info("All specialist agents completed")

    logger.info("Final synthesis started")

    synthesis_prompt = f"""
You are the Lead Business Analyst.

Combine these specialist findings into a concise business analysis.

PRODUCT ANALYST:
{json.dumps(product_findings, ensure_ascii=False)}

REGIONAL ANALYST:
{json.dumps(region_findings, ensure_ascii=False)}

SQL VALIDATION:
{json.dumps(sql_findings, ensure_ascii=False)}

Requirements:
- Summarize overall sales performance.
- Identify the best-performing product and region.
- Include meaningful product and regional insights.
- Provide supported recommendations.
- Use SQL as the source of truth for all numerical values.
- Do not invent figures, trends or dates.
- Do not claim profit or profitability.
- Use INR currency.
- Return valid JSON only.

Required JSON:
{{
    "overall_performance": "",
    "total_records": 0,
    "total_units": 0,
    "total_revenue": 0,
    "average_revenue_per_unit": 0,
    "top_product": "",
    "top_region": "",
    "insights": [],
    "recommendations": []
}}
"""

    try:

        final_result = await generate_response(
            synthesis_prompt,
            agent_name="final_synthesis"
        )

        final_analysis = parse_json_response(final_result)

        logger.info("LLM final synthesis completed")

    except Exception:

        logger.exception(
            "Final synthesis LLM failed | using deterministic fallback"
        )

        total_records = totals.get("total_records", 0) or 0
        total_units = totals.get("total_units", 0) or 0
        total_revenue = totals.get("total_revenue", 0) or 0

        average_revenue = totals.get(
            "average_revenue_per_unit",
            0
        ) or 0

        final_analysis = {
            "overall_performance": (
                f"The business recorded INR {total_revenue:,.2f} "
                f"in revenue across {total_records} records "
                f"and {total_units} units. "
                f"Average revenue per unit was INR {average_revenue:,.2f}."
            ),
            "total_records": total_records,
            "total_units": total_units,
            "total_revenue": total_revenue,
            "average_revenue_per_unit": average_revenue,
            "top_product": top_product_data.get("product", "Unknown"),
            "top_region": top_region_data.get("region", "Unknown"),
            "insights": (
                product_findings.get("product_insights", [])
                + region_findings.get("regional_insights", [])
            ),
            "recommendations": (
                product_findings.get("recommendations", [])
                + region_findings.get("recommendations", [])
            )
        }

    # --------------------------------------------------
    # ENFORCE SQL-VERIFIED NUMBERS
    # --------------------------------------------------

    final_analysis.update({
        "total_records": totals.get("total_records"),
        "total_units": totals.get("total_units"),
        "total_revenue": totals.get("total_revenue"),
        "average_revenue_per_unit": totals.get(
            "average_revenue_per_unit"
        ),
        "top_product": top_product_data.get("product", "Unknown"),
        "top_region": top_region_data.get("region", "Unknown")
    })

    # --------------------------------------------------
    # STANDARDIZE INR CURRENCY FORMATTING
    # --------------------------------------------------

    if isinstance(final_analysis.get("overall_performance"), str):

        final_analysis["overall_performance"] = (
            format_currency_in_answer(
                final_analysis["overall_performance"]
            )
        )

    for field in ["insights", "recommendations"]:

        if isinstance(final_analysis.get(field), list):

            final_analysis[field] = [
                format_currency_in_answer(item)
                if isinstance(item, str)
                else item
                for item in final_analysis[field]
            ]

    logger.info(
        "INR currency formatting completed"
    )

    logger.info(
        "Parallel analysis completed | duration=%.3fs",
        time.perf_counter() - node_start
    )

    return {
        "tool_result": final_analysis
    }


# --------------------------------------------------
# RESPONSE NODE — STANDARDIZED API RESPONSE
# --------------------------------------------------

def response_node(state: AgentState):

    result = state.get("tool_result")
    agent = state.get("next_agent", "unknown")

    logger.info(
        "Building standardized response | agent=%s",
        agent
    )

    if not result:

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

            answer = (
                f"Successfully retrieved {len(sales_data)} "
                f"sales transactions."
            )

            data = sales_data
            total_records = len(sales_data)
            generated_sql = None

        elif agent == "region_analyst":

            region_data = (
                result
                if isinstance(result, list)
                else []
            )

            answer = (
                f"Successfully retrieved sales data for "
                f"{len(region_data)} regions."
            )

            data = region_data
            total_records = len(region_data)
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

            analytics_data = result.get(
                "analytics_data", {}
            )

            business_analysis = result.get(
                "business_analysis", {}
            )

            overall = analytics_data.get("overall", {})

            total_revenue = overall.get("total_revenue", 0) or 0
            total_transactions = overall.get("total_transactions", 0) or 0
            total_units = overall.get("total_units_sold", 0) or 0

            executive_summary = business_analysis.get(
                "executive_summary",
                "Sales analytics completed."
            )

            key_findings = business_analysis.get("key_findings", [])
            risks = business_analysis.get("risks", [])
            recommendations = business_analysis.get("recommendations", [])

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
                    f"- {recommendation}" for recommendation in recommendations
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

            total_records = result.get(
                "calculations", {}
            ).get("total_records", 0)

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

        response = {
            "answer": answer,
            "data": data,
            "metadata": {
                "agent": agent,
                "total_records": total_records,
                "generated_sql": generated_sql
            }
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

        answer = (
            "I need a little more context to answer that. "
            "Which product or region are you referring to? "
            "For example: Laptop, Mobile, Tablet, "
            "North, South, East, or West."
        )

        agent = "clarification"

        logger.info(
            "Clarification response generated"
        )

    else:

        answer = (
            "I can currently answer questions about sales, "
            "revenue, products, and regions. "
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
