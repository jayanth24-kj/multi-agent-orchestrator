
import asyncio
import pytest
import json
from types import SimpleNamespace

import app.orchestrator.nodes as orchestrator_nodes
from langchain_core.messages import HumanMessage

from app.orchestrator.graph import workflow
from app.orchestrator.nodes import (
    supervisor_node,
    unsupported_node,
    _handle_parallel_source_results
)


def test_graph_has_expected_nodes():

    expected_nodes = {
        "supervisor",
        "sales_analyst",
        "sales_analysis",
        "sql_agent",
        "parallel_analysis",
        "planned_analysis",
        "response",
        "unsupported"
    }

    actual_nodes = set(workflow.nodes.keys())

    assert expected_nodes.issubset(actual_nodes)


@pytest.mark.parametrize(
    "message, expected_agent",
    [
        ("Show me all sales", "sales_analyst"),
        ("Show sales by region", "unsupported"),
        (
            "Show me the sales for East region and which product is maximum sold?",
            "unsupported"
        ),
        (
            "For South region, which product sold the most units?",
            "unsupported"
        ),
        ("Show monthly revenue", "sales_analytics"),
        ("Analyze monthly sales performance", "sales_analytics"),
        ("Show total units sold per month", "sales_analytics"),
        ("Which product has the highest revenue?", "sql_agent"),
        (
            "Which product has the highest revenue, and what is its revenue?",
            "sql_agent"
        ),
        ("What is its revenue?", "unsupported"),
        ("Analyze the sales data", "sales_analysis"),
        (
            "Calculate revenue and summarize monthly performance",
            "planned_analysis"
        ),
        (
            "Calculate total revenue and provide business recommendations",
            "planned_analysis"
        ),
        (
            "Calculate total revenue for East region and summarize monthly performance",
            "unsupported"
        ),
        (
            "Calculate total revenue and provide business recommendations for East region",
            "unsupported"
        ),
        (
            "Analyze sales performance across products and regions",
            "unsupported"
        ),
        ("What is the weather today?", "unsupported")
    ]
)
@pytest.mark.asyncio
async def test_supervisor_rule_based_routing(
    message,
    expected_agent
):

    state = {
        "messages": [
            HumanMessage(content=message)
        ],
        "user_message": message,
        "next_agent": "",
        "tool_result": None,
        "final_response": {}
    }

    result = await supervisor_node(state)

    assert result["next_agent"] == expected_agent


@pytest.mark.asyncio
async def test_unsupported_node_response():

    state = {
        "messages": [],
        "user_message": "What is the weather today?",
        "next_agent": "unsupported",
        "tool_result": None,
        "final_response": {}
    }

    result = await unsupported_node(state)

    response = result["final_response"]

    assert response["metadata"]["agent"] == "unsupported"
    assert response["data"] is None
    assert "sales" in response["answer"].lower()





def test_parallel_source_errors_do_not_leak_exception_messages(caplog):

    secret_message = "PRIVATE_DATABASE_ERROR_TOKEN"
    source_results = (
        RuntimeError(secret_message),
        [],
        [],
        {
            "status": "ok",
            "rows": [{
                "total_order_items": 1,
                "total_orders": 1,
                "total_units": 2,
                "total_revenue": 100,
                "average_revenue_per_unit": 50,
            }],
        },
    )

    caplog.set_level("ERROR")
    _handle_parallel_source_results(source_results)

    assert secret_message not in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert "source=product_sales" in caplog.text


def test_required_source_failure_suppresses_exception_chain():

    secret_message = "PRIVATE_TOTALS_ERROR_TOKEN"
    source_results = (
        [],
        [],
        [],
        RuntimeError(secret_message),
    )

    with pytest.raises(RuntimeError) as captured:
        _handle_parallel_source_results(source_results)

    assert (
        "Required overall sales totals source is unavailable."
        in str(captured.value)
    )
    assert secret_message not in str(captured.value)
    assert captured.value.__cause__ is None
    assert captured.value.__suppress_context__ is True
def test_parallel_source_results_isolate_optional_failures():

    source_results = (
        RuntimeError("Product query failed"),
        RuntimeError("Customer-state query failed"),
        [{
            "state": "Maharashtra",
            "total_orders": 2,
            "total_units": 5,
            "total_revenue": 1000,
        }],
        {
            "status": "ok",
            "rows": [{
                "total_order_items": 2,
                "total_orders": 2,
                "total_units": 5,
                "total_revenue": 1000,
                "average_revenue_per_unit": 200,
            }],
        },
    )

    products, customer_states, warehouse_states, totals = (
        _handle_parallel_source_results(source_results)
    )

    assert products == []
    assert customer_states == []
    assert warehouse_states[0]["state"] == "Maharashtra"
    assert totals["total_revenue"] == 1000


def test_parallel_source_results_reject_required_totals_failure():

    source_results = (
        [],
        [],
        [],
        RuntimeError("Totals query failed"),
    )

    with pytest.raises(
        RuntimeError,
        match="Required overall sales totals source is unavailable",
    ):
        _handle_parallel_source_results(source_results)


def test_parallel_source_results_reject_invalid_totals():

    source_results = (
        [],
        [],
        [],
        {"status": "ok", "rows": []},
    )

    with pytest.raises(
        RuntimeError,
        match="returned invalid data",
    ):
        _handle_parallel_source_results(source_results)



@pytest.mark.asyncio
async def test_parallel_node_continues_after_optional_source_failures(monkeypatch):

    agent_calls = []
    captured_queries = []

    async def fake_call_mcp_tool(tool_name, arguments=None):

        if tool_name == "fetch_sales_by_customer_state":
            raise RuntimeError("Simulated customer-state failure")

        if tool_name == "fetch_sales_by_warehouse_state":
            raise RuntimeError("Simulated warehouse-state failure")

        assert tool_name == "execute_business_query"
        query = arguments["query"]
        captured_queries.append(query)

        if "COUNT(DISTINCT order_id)" in query:
            return {
                "status": "ok",
                "rows": [{
                    "total_order_items": 24956,
                    "total_orders": 10000,
                    "total_units": 50000,
                    "total_revenue": 4067000,
                    "average_revenue_per_unit": 81.34,
                }],
            }

        return {
            "status": "ok",
            "rows": [{
                "product": "Laptop",
                "units_sold": 50,
                "total_revenue": 2000000,
                "revenue_contribution_percent": 49.18,
            }],
        }

    async def fake_generate_response(prompt, agent_name=None):

        agent_calls.append(agent_name)

        if agent_name == "product_analyst":
            assert "public.order_items" in prompt
            return json.dumps({
                "top_product": "Laptop",
                "highest_volume_product": "Laptop",
                "product_insights": ["Laptop generated strong revenue."],
                "recommendations": [],
            })

        if agent_name == "geography_analyst":
            assert "CUSTOMER-STATE SALES:" in prompt
            assert "WAREHOUSE-STATE SALES:" in prompt
            assert "[]" in prompt
            return json.dumps({
                "top_customer_state": "Unknown",
                "highest_volume_customer_state": "Unknown",
                "top_warehouse_state": "Unknown",
                "highest_volume_warehouse_state": "Unknown",
                "customer_state_insights": [],
                "warehouse_state_insights": [],
                "recommendations": [],
            })

        if agent_name == "final_synthesis":
            assert "total_order_items" in prompt
            assert "total_orders" in prompt
            return json.dumps({
                "overall_performance": "Sales generated INR 4,067,000.",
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
                "recommendations": [],
            })

        raise AssertionError(f"Unexpected agent: {agent_name}")

    monkeypatch.setattr(
        orchestrator_nodes, "call_mcp_tool", fake_call_mcp_tool
    )
    monkeypatch.setattr(
        orchestrator_nodes, "generate_response", fake_generate_response
    )

    result = await orchestrator_nodes.parallel_analysis_node({})
    analysis = result["tool_result"]

    assert analysis["total_revenue"] == 4067000
    assert analysis["total_units"] == 50000
    assert analysis["total_records"] == 24956
    assert analysis["total_order_items"] == 24956
    assert analysis["total_orders"] == 10000
    assert analysis["top_product"] == "Laptop"
    assert analysis["top_customer_state"] == "Unknown"
    assert analysis["top_warehouse_state"] == "Unknown"

    assert len(captured_queries) == 2
    assert all("public.order_items" in query for query in captured_queries)
    assert all("quantity * unit_price" not in query for query in captured_queries)
    assert set(agent_calls) == {
        "product_analyst",
        "geography_analyst",
        "final_synthesis",
    }


@pytest.mark.asyncio
async def test_parallel_node_rejects_required_totals_failure(monkeypatch):

    async def fake_call_mcp_tool(tool_name, arguments=None):

        if tool_name in (
            "fetch_sales_by_customer_state",
            "fetch_sales_by_warehouse_state",
        ):
            return []

        assert tool_name == "execute_business_query"
        query = arguments["query"]

        if "COUNT(DISTINCT order_id)" in query:
            raise RuntimeError("Simulated required totals failure")

        return {
            "status": "ok",
            "rows": [],
        }

    async def unexpected_generate_response(prompt, agent_name=None):
        raise AssertionError(
            "LLM must not execute without required totals."
        )

    monkeypatch.setattr(
        orchestrator_nodes, "call_mcp_tool", fake_call_mcp_tool
    )
    monkeypatch.setattr(
        orchestrator_nodes, "generate_response",
        unexpected_generate_response,
    )

    with pytest.raises(
        RuntimeError,
        match="Required overall sales totals source is unavailable",
    ):
        await orchestrator_nodes.parallel_analysis_node({})

def test_parallel_source_cancellation_is_not_swallowed():

    source_results = (
        asyncio.CancelledError(),
        [],
        [],
        {
            "total_revenue": 100
        }
    )

    with pytest.raises(asyncio.CancelledError):
        _handle_parallel_source_results(source_results)


def test_parallel_source_system_exceptions_are_not_swallowed():

    source_results = (
        KeyboardInterrupt(),
        [],
        [],
        {
            "total_revenue": 100
        }
    )

    with pytest.raises(KeyboardInterrupt):
        _handle_parallel_source_results(source_results)

@pytest.mark.asyncio
async def test_monthly_only_report_isolated_from_other_analytics(monkeypatch):

    analytics_data = {
        "overall": {
            "total_revenue": 999999,
            "total_units_sold": 999,
            "total_transactions": 99
        },
        "product_performance": [
            {"product": "SECRET_PRODUCT_DATA"}
        ],
        "regional_performance": [
            {"region": "SECRET_REGION_DATA"}
        ],
        "monthly_performance": [
            {
                "month": "2026-01",
                "revenue": 1000,
                "units_sold": 10,
                "total_transactions": 2
            },
            {
                "month": "2026-02",
                "revenue": 2000,
                "units_sold": 20,
                "total_transactions": 4
            }
        ]
    }

    captured = {}

    def fake_get_sales_summary():
        return analytics_data

    async def fake_generate_response(
        prompt,
        system_instruction=None,
        json_mode=None,
        agent_name=None
    ):
        captured["prompt"] = prompt
        captured["agent_name"] = agent_name
        captured["json_mode"] = json_mode

        return json.dumps({
            "executive_summary": "Untrusted LLM summary.",
            "key_findings": ["Untrusted LLM finding."],
            "risks": ["Unrelated product risk."],
            "recommendations": ["Unrelated regional recommendation."]
        })

    monkeypatch.setattr(
        orchestrator_nodes,
        "get_sales_summary",
        fake_get_sales_summary
    )
    monkeypatch.setattr(
        orchestrator_nodes,
        "generate_response",
        fake_generate_response
    )

    result = await orchestrator_nodes.sales_analytics_node({
        "user_message": "Show monthly revenue and units sold for each month only."
    })

    tool_result = result["tool_result"]
    analysis = tool_result["business_analysis"]

    # Monthly-only analytics must use deterministic SQL-derived findings.
    # The LLM must not be called for this report type.
    assert captured == {}

    analysis_text = json.dumps(analysis)
    assert "SECRET_PRODUCT_DATA" not in analysis_text
    assert "SECRET_REGION_DATA" not in analysis_text
    assert "999999" not in analysis_text

    assert tool_result["report_type"] == "monthly"
    assert analysis["risks"] == []
    assert analysis["recommendations"] == []

    assert "3,000.00" in analysis["executive_summary"]
    assert "30 units" in analysis["executive_summary"]
    assert "6 transactions" in analysis["executive_summary"]

    assert len(analysis["key_findings"]) == 7
    assert "2026-02" in analysis["key_findings"][0]
    assert "highest monthly revenue" in analysis["key_findings"][0]
    assert "2026-01" in analysis["key_findings"][1]
    assert "lowest monthly revenue" in analysis["key_findings"][1]

    monthly_rows = tool_result["analytics_data"]["monthly_performance"]

    assert monthly_rows[0]["average_transaction_value"] == 500
    assert monthly_rows[1]["average_transaction_value"] == 500

    assert any(
        "Revenue change from 2026-01 to 2026-02" in finding
        for finding in analysis["key_findings"]
    )







# --------------------------------------------------
@pytest.mark.parametrize(
    "message, expected_agent, expected_clarification",
    [
        ("Show sales by customer state", "sql_agent", False),
        ("Show sales by warehouse state", "sql_agent", False),
        ("Show sales by region", "unsupported", True),
        ("Analyze sales performance across products and regions", "unsupported", True),
        ("Calculate total revenue for East region and summarize monthly performance", "unsupported", True),
        ("Calculate total revenue and provide business recommendations for East region", "unsupported", True),
        ("Show sales in Maharashtra", "unsupported", True),
        ("Show sales for South", "unsupported", True),
    ]
)
@pytest.mark.asyncio
async def test_supervisor_routes_geography_dimensions(
    message,
    expected_agent,
    expected_clarification
):
    state = {
        "messages": [HumanMessage(content=message)],
        "user_message": message,
        "next_agent": "",
        "tool_result": None,
        "final_response": {}
    }

    result = await supervisor_node(state)

    assert result["next_agent"] == expected_agent
    assert result.get("clarification_required", False) is expected_clarification

    if expected_clarification:
        assert "customer state" in result["clarification_message"]
        assert "warehouse state" in result["clarification_message"]


# BOUNDED PLANNER TESTS
# --------------------------------------------------

@pytest.mark.parametrize(
    "task_count",
    [2, 3]
)
def test_validate_planned_tasks_accepts_valid_plans(task_count):

    tasks = [
        {
            "agent": "sql_agent",
            "question": f"Calculate metric {index}",
            "expected_result": f"Metric {index} value"
        }
        for index in range(task_count)
    ]

    result = orchestrator_nodes.validate_planned_tasks({
        "tasks": tasks
    })

    assert len(result) == task_count
    assert result[0]["agent"] == "sql_agent"


@pytest.mark.parametrize(
    "plan",
    [
        None,
        {},
        {"tasks": []},
        {"tasks": [{}]},
        {
            "tasks": [
                {
                    "agent": "unsupported",
                    "question": "Show sales",
                    "expected_result": "Sales data"
                },
                {
                    "agent": "sql_agent",
                    "question": "Calculate revenue",
                    "expected_result": "Revenue"
                }
            ]
        },
        {
            "tasks": [
                {
                    "agent": "sql_agent",
                    "question": "Calculate revenue",
                    "expected_result": "Revenue"
                },
                {
                    "agent": "sql_agent",
                    "question": " calculate   revenue ",
                    "expected_result": "Revenue"
                }
            ]
        },
        {
            "tasks": [
                {
                    "agent": "sql_agent",
                    "question": "x" * 1001,
                    "expected_result": "Revenue"
                },
                {
                    "agent": "sales_analyst",
                    "question": "Show sales",
                    "expected_result": "Sales"
                }
            ]
        },
        {
            "tasks": [
                {
                    "agent": "sql_agent",
                    "question": "Calculate revenue",
                    "expected_result": "x" * 501
                },
                {
                    "agent": "sales_analyst",
                    "question": "Show sales",
                    "expected_result": "Sales"
                }
            ]
        }
    ]
)
def test_validate_planned_tasks_rejects_invalid_plans(plan):

    with pytest.raises((ValueError, TypeError)):
        orchestrator_nodes.validate_planned_tasks(plan)


@pytest.mark.asyncio
async def test_planner_executes_tasks_sequentially_and_preserves_partial_failure(
    monkeypatch
):

    execution_order = []

    async def mock_generate_response(*args, **kwargs):

        return json.dumps({
            "tasks": [
                {
                    "agent": "sql_agent",
                    "question": "Calculate total revenue",
                    "expected_result": "Total revenue"
                },
                {
                    "agent": "sales_analytics",
                    "question": "Summarize monthly performance",
                    "expected_result": "Monthly business insights"
                }
            ]
        })

    async def successful_specialist(state):

        execution_order.append("sql_agent")

        return {
            "tool_result": {
                "total_revenue": 4067000
            }
        }

    async def failing_specialist(state):

        execution_order.append("sales_analytics")

        raise RuntimeError("Simulated specialist failure")

    monkeypatch.setattr(
        orchestrator_nodes,
        "generate_response",
        mock_generate_response
    )

    monkeypatch.setitem(
        orchestrator_nodes.PLANNED_AGENT_NODES,
        "sql_agent",
        successful_specialist
    )

    monkeypatch.setitem(
        orchestrator_nodes.PLANNED_AGENT_NODES,
        "sales_analytics",
        failing_specialist
    )

    message = "Calculate revenue and summarize monthly performance"

    state = {
        "messages": [HumanMessage(content=message)],
        "user_message": message,
        "next_agent": "planned_analysis",
        "tool_result": None,
        "final_response": {},
        "planned_tasks": None,
        "task_results": None
    }

    result = await orchestrator_nodes.planned_analysis_node(state)

    assert execution_order == [
        "sql_agent",
        "sales_analytics"
    ]

    assert len(result["planned_tasks"]) == 2
    assert len(result["task_results"]) == 2

    assert result["task_results"][0]["status"] == "success"
    assert result["task_results"][0]["result"]["total_revenue"] == 4067000

    assert result["task_results"][1]["status"] == "failed"
    assert result["task_results"][1]["error_type"] == "RuntimeError"


@pytest.mark.asyncio
async def test_planner_failure_does_not_execute_specialists(monkeypatch):

    specialist_calls = []

    async def failing_planner(*args, **kwargs):
        raise ValueError("Simulated planner failure")

    async def specialist(state):
        specialist_calls.append(True)
        return {"tool_result": []}

    monkeypatch.setattr(
        orchestrator_nodes,
        "generate_response",
        failing_planner
    )

    monkeypatch.setitem(
        orchestrator_nodes.PLANNED_AGENT_NODES,
        "sql_agent",
        specialist
    )

    message = "Calculate revenue and summarize performance"

    state = {
        "messages": [HumanMessage(content=message)],
        "user_message": message,
        "next_agent": "planned_analysis",
        "tool_result": None,
        "final_response": {},
        "planned_tasks": None,
        "task_results": None
    }

    result = await orchestrator_nodes.planned_analysis_node(state)

    assert result["planned_tasks"] == []
    assert result["task_results"][0]["status"] == "failed"
    assert result["task_results"][0]["agent"] == "planner"
    assert specialist_calls == []


@pytest.mark.parametrize(
    "task_results, expected_success, expected_failed",
    [
        (
            [
                {
                    "agent": "sql_agent",
                    "question": "Calculate total revenue",
                    "expected_result": "Total revenue",
                    "status": "success",
                    "result": {"total_revenue": 4067000}
                },
                {
                    "agent": "sales_analytics",
                    "question": "Summarize monthly performance",
                    "expected_result": "Monthly report",
                    "status": "success",
                    "result": {"monthly_performance": []}
                }
            ],
            2,
            0
        ),
        (
            [
                {
                    "agent": "sql_agent",
                    "question": "Calculate total revenue",
                    "expected_result": "Total revenue",
                    "status": "success",
                    "result": {"total_revenue": 4067000}
                },
                {
                    "agent": "sales_analytics",
                    "question": "Summarize monthly performance",
                    "expected_result": "Monthly report",
                    "status": "failed",
                    "error_type": "RuntimeError"
                }
            ],
            1,
            1
        ),
        (
            [
                {
                    "agent": "planner",
                    "question": "Calculate revenue and summarize performance",
                    "expected_result": "Create a valid analytical plan.",
                    "status": "failed",
                    "error_type": "ValueError"
                }
            ],
            0,
            1
        )
    ]
)
def test_planned_analysis_response_reports_task_outcomes(
    task_results,
    expected_success,
    expected_failed
):

    state = {
        "next_agent": "planned_analysis",
        "tool_result": None,
        "task_results": task_results
    }

    result = orchestrator_nodes.response_node(state)

    response = result["final_response"]

    assert response["metadata"]["agent"] == "planned_analysis"
    assert response["metadata"]["successful_tasks"] == expected_success
    assert response["metadata"]["failed_tasks"] == expected_failed
    assert response["data"]["tasks"] == task_results
    assert len(response["answer"]) > 0

    for task in task_results:
        if task.get("status") == "success":
            assert "Findings:" in response["answer"]

            formatted_result = json.dumps(
                task["result"],
                ensure_ascii=False,
                indent=2,
                default=str
            )

            for line in formatted_result.splitlines():
                if line.strip():
                    assert line.strip() in response["answer"]

    if expected_success and expected_failed:
        assert "Partially completed" in response["answer"]
    elif expected_success:
        assert "All planned tasks completed successfully" in response["answer"]
    else:
        assert "none of the" in response["answer"]

    assert len(result["messages"]) == 1



def test_mcp_structured_only_dictionary_response():
    expected = {"status": "ok", "rows": [{"total_units": 12}]}
    result = SimpleNamespace(isError=False, content=[], structuredContent=expected)
    assert orchestrator_nodes._parse_mcp_tool_result(result, "test_tool") == expected


def test_mcp_structured_only_list_response():
    expected = [{"order_item_id": 1}, {"order_item_id": 2}]
    result = SimpleNamespace(isError=False, content=[], structuredContent=expected)
    assert orchestrator_nodes._parse_mcp_tool_result(result, "test_tool") == expected


def test_mcp_json_text_response_preserves_existing_behavior():
    result = SimpleNamespace(
        isError=False,
        content=[SimpleNamespace(text='{"status": "ok"}')],
        structuredContent={"status": "structured"},
    )
    assert orchestrator_nodes._parse_mcp_tool_result(result, "test_tool") == {"status": "ok"}


def test_mcp_plain_text_response_preserves_existing_behavior():
    result = SimpleNamespace(
        isError=False,
        content=[SimpleNamespace(text="plain response")],
        structuredContent={"status": "structured"},
    )
    assert orchestrator_nodes._parse_mcp_tool_result(result, "test_tool") == "plain response"


def test_mcp_empty_response_is_rejected():
    result = SimpleNamespace(isError=False, content=[], structuredContent=None)
    with pytest.raises(RuntimeError, match="empty response"):
        orchestrator_nodes._parse_mcp_tool_result(result, "test_tool")


def test_mcp_error_response_is_rejected():
    result = SimpleNamespace(isError=True, content=[], structuredContent=None)
    with pytest.raises(RuntimeError, match="execution failed"):
        orchestrator_nodes._parse_mcp_tool_result(result, "test_tool")

@pytest.mark.asyncio
async def test_sales_analyst_uses_bounded_postgresql_tool(monkeypatch):

    expected_rows = [
        {"order_item_id": 1, "revenue": "125.50"},
        {"order_item_id": 2, "revenue": "200.00"}
    ]
    calls = []

    async def fake_call_mcp_tool(tool_name, arguments=None):
        calls.append((tool_name, arguments))
        return expected_rows

    monkeypatch.setattr(
        orchestrator_nodes,
        "call_mcp_tool",
        fake_call_mcp_tool
    )

    result = await orchestrator_nodes.sales_analyst_node({})

    assert calls == [("fetch_order_sales", None)]
    assert result["tool_result"] == expected_rows


@pytest.mark.asyncio
async def test_sales_analysis_uses_postgresql_aggregates_and_verified_totals(
    monkeypatch
):

    calls = []
    prompts = []

    async def fake_call_mcp_tool(tool_name, arguments=None):
        calls.append((tool_name, arguments))
        query = arguments["query"]

        assert tool_name == "execute_business_query"
        assert "public.order_items" in query

        if "COUNT(DISTINCT order_id)" in query:
            assert "SUM(line_total)" in query
            assert "quantity * unit_price" not in query
            return {
                "status": "ok",
                "row_count": 1,
                "rows": [{
                    "total_order_items": 24956,
                    "total_orders": 10000,
                    "total_units": 50000,
                    "total_revenue": "1234567.89",
                    "average_revenue_per_unit": "24.6913578"
                }]
            }

        assert "JOIN public.products" in query
        assert "SUM(oi.line_total)" in query
        return {
            "status": "ok",
            "row_count": 1,
            "rows": [{
                "product": "Laptop",
                "units_sold": 1200,
                "total_revenue": "456789.12"
            }]
        }

    async def fake_generate_response(prompt, agent_name=None):
        prompts.append((prompt, agent_name))
        return json.dumps({
            "answer": "Verified sales analysis.",
            "key_findings": ["Laptop leads revenue."],
            "calculations": {
                "total_records": 1,
                "total_order_items": 1,
                "total_orders": 1,
                "total_units": 1,
                "total_revenue": 1
            }
        })

    monkeypatch.setattr(
        orchestrator_nodes,
        "call_mcp_tool",
        fake_call_mcp_tool
    )
    monkeypatch.setattr(
        orchestrator_nodes,
        "generate_response",
        fake_generate_response
    )

    result = await orchestrator_nodes.sales_analysis_node({
        "user_message": "Analyze overall sales and product performance."
    })

    analysis = result["tool_result"]
    calculations = analysis["calculations"]

    assert len(calls) == 2
    assert len(prompts) == 1
    assert prompts[0][1] == "sales_analysis"

    assert calculations["total_records"] == 24956
    assert calculations["total_order_items"] == 24956
    assert calculations["total_orders"] == 10000
    assert calculations["total_units"] == 50000
    assert calculations["total_revenue"] == "1234567.89"
    assert calculations["average_revenue_per_unit"] == "24.6913578"


def test_response_node_reports_sales_page_limit():

    rows = [
        {"order_item_id": index, "revenue": "10.00"}
        for index in range(1000)
    ]

    result = orchestrator_nodes.response_node({
        "next_agent": "sales_analyst",
        "tool_result": rows
    })

    response = result["final_response"]

    assert response["data"] == rows
    assert response["metadata"]["total_records"] == 1000
    assert response["metadata"]["page_size"] == 1000
    assert response["metadata"]["has_more"] is True
    assert "additional records may exist" in response["answer"]


def test_response_node_distinguishes_order_items_from_orders():

    result = orchestrator_nodes.response_node({
        "next_agent": "sales_analysis",
        "tool_result": {
            "answer": "Sales analysis completed.",
            "key_findings": [],
            "calculations": {
                "total_records": 24956,
                "total_order_items": 24956,
                "total_orders": 10000,
                "total_units": 50000,
                "total_revenue": "1234567.89",
                "average_revenue_per_unit": "24.69"
            }
        }
    })

    response = result["final_response"]
    metadata = response["metadata"]

    assert metadata["total_records"] == 24956
    assert metadata["total_order_items"] == 24956
    assert metadata["total_orders"] == 10000


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "answer, expected_dimension",
    [
        ("customer state", "customer state"),
        ("warehouse state", "warehouse state"),
        ("use customer state", "customer state"),
    ],
)
async def test_sql_agent_preserves_original_request_after_geography_clarification(
    monkeypatch,
    answer,
    expected_dimension,
):
    original_request = (
        "What is the revenue difference between Maharashtra and Gujarat?"
    )
    clarification = (
        "The PostgreSQL sales data has two separate geographical dimensions: "
        "customer state and warehouse state. Which one should I use for this analysis?"
    )

    captured = {}

    async def fake_run_sql_agent(question, history):
        captured["question"] = question
        captured["history"] = history
        return {"result": "mock result"}

    monkeypatch.setattr(
        orchestrator_nodes,
        "run_sql_agent",
        fake_run_sql_agent,
    )
    monkeypatch.setattr(
        orchestrator_nodes,
        "build_chat_history",
        lambda messages, limit=4: [],
    )

    state = {
        "user_message": answer,
        "messages": [
            HumanMessage(content=original_request),
            SimpleNamespace(type="ai", content=clarification),
            HumanMessage(content=answer),
        ],
    }

    result = await orchestrator_nodes.sql_agent_node(state)

    question = captured["question"].lower()

    assert result["tool_result"] == {"result": "mock result"}
    assert original_request.lower() in question
    assert expected_dimension in question
    assert "maharashtra" in question
    assert "gujarat" in question
    assert "preserve its requested entities, comparison, and scope" in question
    assert "do not expand it into a full state-wise report" in question


@pytest.mark.asyncio
async def test_sql_agent_leaves_ordinary_follow_up_unchanged(monkeypatch):
    follow_up = "What about Gujarat?"
    captured = {}

    async def fake_run_sql_agent(question, history):
        captured["question"] = question
        return {"result": "mock result"}

    monkeypatch.setattr(
        orchestrator_nodes,
        "run_sql_agent",
        fake_run_sql_agent,
    )
    monkeypatch.setattr(
        orchestrator_nodes,
        "build_chat_history",
        lambda messages, limit=4: [],
    )

    state = {
        "user_message": follow_up,
        "messages": [
            HumanMessage(content="Show revenue for Maharashtra"),
            SimpleNamespace(type="ai", content="Maharashtra revenue is ₹100."),
            HumanMessage(content=follow_up),
        ],
    }

    await orchestrator_nodes.sql_agent_node(state)

    assert captured["question"] == follow_up
