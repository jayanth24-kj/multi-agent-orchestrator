import os
import json
import asyncio
import re
import logging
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
# MCP TOOL CALL HELPER
# --------------------------------------------------

async def call_mcp_tool(
    tool_name: str,
    arguments: dict | None = None
):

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
                    return parsed_results[0]

                return parsed_results

    except Exception as exc:

        logger.exception(
            "MCP communication failed for tool: %s",
            tool_name
        )

        raise RuntimeError(
            f"Unable to execute MCP tool '{tool_name}'."
        ) from exc


# --------------------------------------------------
# SALES ANALYTICS NODE
# --------------------------------------------------

async def sales_analytics_node(state: AgentState):
    """
    Fetch aggregated sales analytics and business insights.
    """

    analytics_data = await asyncio.to_thread(get_sales_summary)

    return {
        "tool_result": analytics_data
    }


# --------------------------------------------------
# SUPERVISOR NODE
# --------------------------------------------------

async def supervisor_node(state: AgentState):

    user_message = state["user_message"].strip()
    query = user_message.lower()

    messages = state.get("messages", [])
    previous_messages = messages[:-1]

    has_history = len(previous_messages) > 0

    # --------------------------------------------------
    # HELPER: MATCH COMPLETE PHRASES
    # --------------------------------------------------

    def matches_phrase(phrases):

        return any(
            re.search(
                r"(?<!\w)" + re.escape(phrase) + r"(?!\w)",
                query
            )
            for phrase in phrases
        )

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

        print("SUPERVISOR: Destructive request blocked")
        print("SUPERVISOR ROUTED TO: unsupported")

        return {
            "next_agent": "unsupported"
        }

    # --------------------------------------------------
    # 2. RULE-BASED FAST PATH
    # --------------------------------------------------

    if not has_history:

        # ----------------------------------------------
        # A. PARALLEL ANALYSIS
        # ----------------------------------------------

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

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: parallel_analysis")

            return {
                "next_agent": "parallel_analysis"
            }

        # ----------------------------------------------
        # B. SALES ANALYTICS
        # ----------------------------------------------

        analytics_phrases = [
            "sales summary",
            "sales dashboard",
            "business insights",
            "sales performance",
            "overall performance",
            "overall sales",
            "business performance",
            "revenue summary",
            "sales overview",
            "monthly sales",
            "monthly revenue",
            "product performance",
            "top performing product",
            "top performing region",
        ]

        if matches_phrase(analytics_phrases):

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: sales_analytics")

            return {
                "next_agent": "sales_analytics"
            }

        # ----------------------------------------------
        # C. GENERAL SALES ANALYSIS
        # ----------------------------------------------

        analysis_keywords = [
            "analyze",
            "analyse",
            "sales analysis",
            "comprehensive analysis",
            "analyze sales",
            "analyse sales",
            "analyze overall",
            "analyse overall",
        ]

        if matches_phrase(analysis_keywords):

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: sales_analysis")

            return {
                "next_agent": "sales_analysis"
            }

        # ----------------------------------------------
        # D. REGION ANALYSIS
        # ----------------------------------------------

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

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: region_analyst")

            return {
                "next_agent": "region_analyst"
            }

        # ----------------------------------------------
        # E. ALL SALES TRANSACTIONS
        # ----------------------------------------------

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

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: sales_analyst")

            return {
                "next_agent": "sales_analyst"
            }

        # ----------------------------------------------
        # F. SPECIFIC SQL QUESTIONS
        # ----------------------------------------------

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
            "for",
            "where",
            "filter",
            "filtered",
            "specific",
            "matching",
            "between",
            "during",
        ]

        if any(
            re.search(
                r"\b" + re.escape(keyword) + r"\b",
                query
            )
            for keyword in sql_keywords
        ):

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: sql_agent")

            return {
                "next_agent": "sql_agent"
            }

        # ----------------------------------------------
        # G. CHECK SALES DOMAIN CONTEXT
        # ----------------------------------------------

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

        if not has_sales_context:

            print("SUPERVISOR: Rule-based routing")
            print("SUPERVISOR ROUTED TO: unsupported")

            return {
                "next_agent": "unsupported"
            }

    # --------------------------------------------------
    # 3. LLM-BASED SUPERVISOR
    # Used for follow-up messages and unmatched requests.
    # --------------------------------------------------

    chat_history = [
        {
            "role": message.type,
            "content": message.content
        }
        for message in previous_messages[-6:]
    ]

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
   rankings and database queries.

4. sales_analysis
   Performs natural-language analysis of raw sales records.

5. sales_analytics
   Retrieves aggregated sales KPIs, overall performance,
   monthly trends, product performance, regional performance
   and deterministic business insights.

6. parallel_analysis
   Performs comprehensive multi-dimensional analysis involving
   product performance, regional performance and cross-dimensional
   business insights using multiple specialist agents.

7. unsupported
   Handles requests unrelated to the sales analytics system
   and destructive database requests.

ROUTING RULES:

- Use conversation history to understand follow-up questions.
- Resolve references such as "it", "its", "that product",
  "that region" and "what about the other one".
- Use sql_agent for specific database questions.
- Use sales_analytics for sales summaries, KPIs, dashboards,
  monthly trends and general business insights.
- Use sales_analysis for natural-language analysis of raw sales records.
- Use parallel_analysis for combined product and regional analysis,
  cross-dimensional insights or comprehensive multi-agent analysis.
- Use sales_analyst only when the user requests all sales transactions.
- Use region_analyst when the user requests regional sales data.
- Use unsupported for unrelated requests.
- Never route destructive database requests to an execution agent.
- Do not answer the user's question yourself.

PREVIOUS CONVERSATION:

{json.dumps(chat_history, default=str)}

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

        raise ValueError(
            f"Invalid supervisor route: {next_agent}"
        )

    print("SUPERVISOR: LLM-based routing")
    print(f"SUPERVISOR ROUTED TO: {next_agent}")
    print(
        f"ROUTING REASON: "
        f"{result.get('reason', 'Not provided')}"
    )

    return {
        "next_agent": next_agent
    }


# --------------------------------------------------
# SALES ANALYST NODE
# --------------------------------------------------

async def sales_analyst_node(state: AgentState):

    sales_data = await call_mcp_tool("fetch_all_sales")

    return {
        "tool_result": sales_data
    }


# --------------------------------------------------
# REGION ANALYST NODE
# --------------------------------------------------

async def region_analyst_node(state: AgentState):

    regional_data = await call_mcp_tool(
        "fetch_sales_by_region"
    )

    return {
        "tool_result": regional_data
    }


# --------------------------------------------------
# SQL AGENT NODE
# --------------------------------------------------

async def sql_agent_node(state: AgentState):

    messages = state.get("messages", [])
    previous_messages = messages[:-1]

    chat_history = [
        {
            "role": message.type,
            "content": message.content
        }
        for message in previous_messages[-4:]
    ]

    result = await run_sql_agent(
        state["user_message"],
        chat_history
    )

    return {
        "tool_result": result
    }


# --------------------------------------------------
# SALES ANALYSIS NODE
# --------------------------------------------------

async def sales_analysis_node(state: AgentState):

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

    return {
        "tool_result": analysis
    }


# --------------------------------------------------
# PARALLEL MULTI-AGENT COLLABORATION
# --------------------------------------------------

async def parallel_analysis_node(state: AgentState):

    print("\nSTARTING MULTI-AGENT COLLABORATION...")

    # --------------------------------------------------
    # STEP 1: COLLECT SOURCE DATA CONCURRENTLY
    # --------------------------------------------------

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

    print("SOURCE DATA COLLECTION COMPLETED.")

    # --------------------------------------------------
    # STEP 2: NORMALIZE SQL RESULTS
    # --------------------------------------------------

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

    # --------------------------------------------------
    # STEP 3: DETERMINISTIC PRODUCT FINDINGS
    # --------------------------------------------------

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
        "top_product": top_product_data.get(
            "product",
            "Unknown"
        ),
        "highest_volume_product": highest_volume_product.get(
            "product",
            "Unknown"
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

    # --------------------------------------------------
    # STEP 4: DETERMINISTIC REGIONAL FINDINGS
    # --------------------------------------------------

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
        "top_region": top_region_data.get(
            "region",
            "Unknown"
        ),
        "highest_volume_region": highest_volume_region.get(
            "region",
            "Unknown"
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
    # STEP 5: PRODUCT ANALYST
    # --------------------------------------------------

    async def product_analyst():

        print("PRODUCT ANALYST: Analyzing product performance...")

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

            return parsed

        except Exception as error:

            print(f"PRODUCT ANALYST LLM FAILED: {error}")
            print("Using SQL-based product fallback.")

            return product_fallback

    # --------------------------------------------------
    # STEP 6: REGIONAL ANALYST
    # --------------------------------------------------

    async def region_analyst():

        print("REGIONAL ANALYST: Analyzing regional performance...")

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

            return parsed

        except Exception as error:

            print(f"REGIONAL ANALYST LLM FAILED: {error}")
            print("Using SQL-based regional fallback.")

            return region_fallback

    # --------------------------------------------------
    # STEP 7: SQL ANALYST
    # --------------------------------------------------

    async def sql_analyst():

        print("SQL ANALYST: Validating numerical findings...")

        return {
            "validated_totals": totals,
            "product_totals": product_sales,
            "regional_totals": regional_sales
        }

    # --------------------------------------------------
    # STEP 8: EXECUTE SPECIALISTS CONCURRENTLY
    # --------------------------------------------------

    product_findings, region_findings, sql_findings = await asyncio.gather(
        product_analyst(),
        region_analyst(),
        sql_analyst()
    )

    print("\nALL SPECIALIST AGENTS COMPLETED.")

    # --------------------------------------------------
    # STEP 9: FINAL SYNTHESIS
    # --------------------------------------------------

    print("\nFINAL SYNTHESIS STARTED...")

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

        print("LLM FINAL SYNTHESIS COMPLETED.")

    except Exception as error:

        print(f"FINAL SYNTHESIS LLM FAILED: {error}")
        print("USING DETERMINISTIC FINAL SYNTHESIS.")

        total_records = totals.get("total_records", 0) or 0
        total_units = totals.get("total_units", 0) or 0
        total_revenue = totals.get("total_revenue", 0) or 0

        average_revenue = totals.get(
            "average_revenue_per_unit",
            0
        ) or 0

        product_name = top_product_data.get(
            "product",
            "Unknown"
        )

        region_name = top_region_data.get(
            "region",
            "Unknown"
        )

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
            "top_product": product_name,
            "top_region": region_name,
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
    # STEP 10: ENFORCE SQL-VERIFIED NUMBERS
    # --------------------------------------------------

    final_analysis.update({
        "total_records": totals.get("total_records"),
        "total_units": totals.get("total_units"),
        "total_revenue": totals.get("total_revenue"),
        "average_revenue_per_unit": totals.get(
            "average_revenue_per_unit"
        ),
        "top_product": top_product_data.get(
            "product",
            "Unknown"
        ),
        "top_region": top_region_data.get(
            "region",
            "Unknown"
        )
    })

    # --------------------------------------------------
    # STEP 11: STANDARDIZE INR CURRENCY FORMATTING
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

    print("INR CURRENCY FORMATTING COMPLETED.")
    print("FINAL SYNTHESIS COMPLETED.")

    return {
        "tool_result": final_analysis
    }


# --------------------------------------------------
# RESPONSE NODE — STANDARDIZED API RESPONSE
# --------------------------------------------------

def response_node(state: AgentState):

    result = state.get("tool_result")
    agent = state.get("next_agent", "unknown")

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

        # ------------------------------------------
        # SALES ANALYST
        # ------------------------------------------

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

        # ------------------------------------------
        # REGION ANALYST
        # ------------------------------------------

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

        # ------------------------------------------
        # SQL AGENT
        # ------------------------------------------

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

        # ------------------------------------------
        # SALES ANALYTICS
        # ------------------------------------------

        elif agent == "sales_analytics":

            overall = result.get("overall", {})

            total_revenue = overall.get(
                "total_revenue", 0
            ) or 0

            total_transactions = overall.get(
                "total_transactions", 0
            ) or 0

            total_units = overall.get(
                "total_units_sold", 0
            ) or 0

            answer = (
                f"Sales analytics completed. "
                f"Total revenue: INR {total_revenue:,.2f} "
                f"across {total_transactions} transactions, "
                f"with {total_units} units sold."
            )

            data = result
            total_records = total_transactions
            generated_sql = None

        # ------------------------------------------
        # SALES ANALYSIS
        # ------------------------------------------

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

        # ------------------------------------------
        # PARALLEL ANALYSIS
        # ------------------------------------------

        elif agent == "parallel_analysis":

            answer = result.get(
                "overall_performance",
                "Multi-agent analysis completed."
            )

            data = result

            total_records = result.get(
                "total_records",
                0
            )

            generated_sql = None

        # ------------------------------------------
        # FALLBACK
        # ------------------------------------------

        else:

            answer = "Request processed successfully."

            data = result

            total_records = (
                len(data)
                if isinstance(data, list)
                else 0
            )

            generated_sql = None

        # ------------------------------------------
        # STANDARDIZED RESPONSE
        # ------------------------------------------

        response = {
            "answer": answer,
            "data": data,
            "metadata": {
                "agent": agent,
                "total_records": total_records,
                "generated_sql": generated_sql
            }
        }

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

    response = {
        "answer": (
            "I can currently answer questions about sales, "
            "revenue, products, and regions. "
            "Please ask me a sales-related question."
        ),
        "data": None,
        "metadata": {
            "agent": "unsupported",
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
