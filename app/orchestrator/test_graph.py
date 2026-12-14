
import pytest

from langchain_core.messages import HumanMessage

from app.orchestrator.graph import workflow
from app.orchestrator.nodes import (
    supervisor_node,
    unsupported_node
)


def test_graph_has_expected_nodes():

    expected_nodes = {
        "supervisor",
        "sales_analyst",
        "region_analyst",
        "sales_analysis",
        "sql_agent",
        "parallel_analysis",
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
        ("Which product has the highest revenue?", "sql_agent"),
        ("Analyze the sales data", "sales_analysis"),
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
