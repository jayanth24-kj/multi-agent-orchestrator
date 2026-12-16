
import asyncio
import pytest
import json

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
        "region_analyst",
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
        ("Show sales by region", "region_analyst"),
        (
            "Show me the sales for East region and which product is maximum sold?",
            "sql_agent"
        ),
        (
            "For South region, which product sold the most units?",
            "sql_agent"
        ),
        ("Show monthly revenue", "sales_analytics"),
        ("Analyze monthly sales performance", "sales_analytics"),
        ("Show total units sold per month", "sales_analytics"),
        ("Which product has the highest revenue?", "sql_agent"),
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
            "planned_analysis"
        ),
        (
            "Calculate total revenue and provide business recommendations for East region",
            "planned_analysis"
        ),
        (
            "Analyze sales performance across products and regions",
            "parallel_analysis"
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
            "total_records": 1,
            "total_units": 2,
            "total_revenue": 100,
            "average_revenue_per_unit": 50
        }
    )

    caplog.set_level("ERROR")

    _handle_parallel_source_results(source_results)

    assert secret_message not in caplog.text
    assert "error_type=RuntimeError" in caplog.text
    assert "source=all_sales" in caplog.text


def test_required_source_failure_suppresses_exception_chain():

    secret_message = "PRIVATE_TOTALS_ERROR_TOKEN"

    source_results = (
        [],
        [],
        [],
        RuntimeError(secret_message)
    )

    with pytest.raises(RuntimeError) as captured:
        _handle_parallel_source_results(source_results)

    assert "Required overall sales totals source is unavailable." in str(captured.value)
    assert secret_message not in str(captured.value)
    assert captured.value.__cause__ is None
    assert captured.value.__suppress_context__ is True
def test_parallel_source_results_isolate_optional_failures():

    source_results = (
        RuntimeError("Raw sales fetch failed"),
        RuntimeError("Regional query failed"),
        [{"product": "Laptop", "total_revenue": 1000}],
        {
            "total_records": 2,
            "total_units": 5,
            "total_revenue": 1000,
            "average_revenue_per_unit": 200
        }
    )

    all_sales, regional, products, totals = (
        _handle_parallel_source_results(source_results)
    )

    assert all_sales == []
    assert regional == []
    assert products == [{"product": "Laptop", "total_revenue": 1000}]
    assert totals["total_revenue"] == 1000


def test_parallel_source_results_reject_required_totals_failure():

    source_results = (
        [],
        [],
        [],
        RuntimeError("Totals query failed")
    )

    with pytest.raises(
        RuntimeError,
        match="Required overall sales totals source is unavailable"
    ):
        _handle_parallel_source_results(source_results)


def test_parallel_source_results_reject_invalid_totals():

    source_results = (
        [],
        [],
        [],
        []
    )

    with pytest.raises(
        RuntimeError,
        match="returned invalid data"
    ):
        _handle_parallel_source_results(source_results)



@pytest.mark.asyncio
async def test_parallel_node_continues_after_optional_source_failures(monkeypatch):

    agent_calls = []

    async def fake_call_mcp_tool(tool_name, arguments=None):

        if tool_name == "fetch_all_sales":
            raise RuntimeError("Simulated raw sales failure")

        if tool_name == "fetch_sales_by_region":
            raise RuntimeError("Simulated regional failure")

        query = arguments["query"]

        if "total_records" in query:
            return {
                "total_records": 10,
                "total_units": 147,
                "total_revenue": 4067000,
                "average_revenue_per_unit": 27666.67
            }

        return [{
            "product": "Laptop",
            "units_sold": 50,
            "total_revenue": 2000000,
            "revenue_contribution_percent": 49.18
        }]

    async def fake_generate_response(prompt, agent_name=None):

        agent_calls.append(agent_name)

        if agent_name == "product_analyst":
            return json.dumps({
                "top_product": "Laptop",
                "highest_volume_product": "Laptop",
                "product_insights": ["Laptop generated strong revenue."],
                "recommendations": []
            })

        if agent_name == "region_analyst":
            assert "REGIONAL DATA:" in prompt
            assert "[]" in prompt
            return json.dumps({
                "top_region": "Unknown",
                "highest_volume_region": "Unknown",
                "regional_insights": [],
                "recommendations": []
            })

        if agent_name == "final_synthesis":
            return json.dumps({
                "overall_performance": "Sales generated INR 4,067,000.",
                "total_records": 0,
                "total_units": 0,
                "total_revenue": 0,
                "average_revenue_per_unit": 0,
                "top_product": "",
                "top_region": "",
                "insights": [],
                "recommendations": []
            })

        raise AssertionError(f"Unexpected agent: {agent_name}")

    monkeypatch.setattr(orchestrator_nodes, "call_mcp_tool", fake_call_mcp_tool)
    monkeypatch.setattr(orchestrator_nodes, "generate_response", fake_generate_response)

    result = await orchestrator_nodes.parallel_analysis_node({})
    analysis = result["tool_result"]

    assert analysis["total_revenue"] == 4067000
    assert analysis["total_units"] == 147
    assert analysis["total_records"] == 10
    assert analysis["top_product"] == "Laptop"
    assert analysis["top_region"] == "Unknown"

    assert set(agent_calls) == {
        "product_analyst",
        "region_analyst",
        "final_synthesis"
    }


@pytest.mark.asyncio
async def test_parallel_node_rejects_required_totals_failure(monkeypatch):

    async def fake_call_mcp_tool(tool_name, arguments=None):

        if tool_name in ("fetch_all_sales", "fetch_sales_by_region"):
            return []

        query = arguments["query"]

        if "total_records" in query:
            raise RuntimeError("Simulated required totals failure")

        return []

    async def unexpected_generate_response(prompt, agent_name=None):
        raise AssertionError("LLM must not execute without required totals.")

    monkeypatch.setattr(orchestrator_nodes, "call_mcp_tool", fake_call_mcp_tool)
    monkeypatch.setattr(orchestrator_nodes, "generate_response", unexpected_generate_response)

    with pytest.raises(
        RuntimeError,
        match="Required overall sales totals source is unavailable"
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

    prompt_data = captured["prompt"].split(
        "SALES ANALYTICS DATA:\n",
        1
    )[1].split("\n\nYour tasks:", 1)[0]

    supplied_data = json.loads(prompt_data)

    assert set(supplied_data) == {"monthly_performance"}
    assert supplied_data["monthly_performance"] == [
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

    assert "SECRET_PRODUCT_DATA" not in captured["prompt"]
    assert "SECRET_REGION_DATA" not in captured["prompt"]
    assert "999999" not in captured["prompt"]

    assert captured["agent_name"] == "sales_analytics"
    assert captured["json_mode"] is True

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

@pytest.mark.asyncio
async def test_region_analyst_passes_requested_region(monkeypatch):
    captured = {}

    async def fake_call_mcp_tool(tool_name, arguments=None):
        captured["tool_name"] = tool_name
        captured["arguments"] = arguments
        return {
            "region": "South",
            "total_units": 57,
            "total_revenue": 1446000
        }

    monkeypatch.setattr(
        orchestrator_nodes,
        "call_mcp_tool",
        fake_call_mcp_tool
    )

    result = await orchestrator_nodes.region_analyst_node({
        "user_message": "Show me South region sales"
    })

    assert captured["tool_name"] == "fetch_sales_by_region"
    assert captured["arguments"] == {"region": "South"}
    assert result["tool_result"][0]["region"] == "South"


@pytest.mark.asyncio
async def test_region_analyst_keeps_generic_all_region_request(monkeypatch):
    captured = {}

    async def fake_call_mcp_tool(tool_name, arguments=None):
        captured["tool_name"] = tool_name
        captured["arguments"] = arguments
        return [
            {"region": "South"},
            {"region": "North"},
            {"region": "East"},
            {"region": "West"}
        ]

    monkeypatch.setattr(
        orchestrator_nodes,
        "call_mcp_tool",
        fake_call_mcp_tool
    )

    result = await orchestrator_nodes.region_analyst_node({
        "user_message": "Show sales by region"
    })

    assert captured["tool_name"] == "fetch_sales_by_region"
    assert captured["arguments"] == {}
    assert len(result["tool_result"]) == 4


@pytest.mark.parametrize(
    "message",
    [
        "Show me South region sales",
        "Show sales for South",
        "Show revenue in North"
    ]
)
@pytest.mark.asyncio
async def test_supervisor_routes_specific_region_requests(
    message
):
    state = {
        "messages": [HumanMessage(content=message)],
        "user_message": message,
        "next_agent": "",
        "tool_result": None,
        "final_response": {}
    }

    result = await supervisor_node(state)

    assert result["next_agent"] == "region_analyst"


# --------------------------------------------------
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
