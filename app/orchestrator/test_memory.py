import pytest
from uuid import uuid4

from langchain_core.messages import HumanMessage, AIMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import StateGraph, START, END

from app.config import settings
from app.orchestrator.state import AgentState


@pytest.mark.asyncio
async def test_conversation_memory_persists_between_requests():
    thread_id = f"memory-test-{uuid4()}"

    async with AsyncPostgresSaver.from_conn_string(
        settings.get_checkpoint_connection_string()
    ) as checkpointer:

        graph = StateGraph(AgentState)

        async def memory_node(state: AgentState):
            return {
                "messages": [
                    AIMessage(
                        content=f"Processed: {state['user_message']}"
                    )
                ],
                "final_response": {
                    "answer": "Memory test successful"
                }
            }

        graph.add_node("memory", memory_node)
        graph.add_edge(START, "memory")
        graph.add_edge("memory", END)

        app = graph.compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "thread_id": thread_id
            }
        }

        first_result = await app.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="Which product has the highest revenue?"
                    )
                ],
                "user_message": "Which product has the highest revenue?",
                "next_agent": "",
                "tool_result": None,
                "final_response": {}
            },
            config=config
        )

        second_result = await app.ainvoke(
            {
                "messages": [
                    HumanMessage(
                        content="What about its average selling price?"
                    )
                ],
                "user_message": "What about its average selling price?",
                "next_agent": "",
                "tool_result": None,
                "final_response": {}
            },
            config=config
        )

        assert len(first_result["messages"]) == 2
        assert len(second_result["messages"]) == 4

        assert second_result["messages"][0].content == (
            "Which product has the highest revenue?"
        )

        assert second_result["messages"][2].content == (
            "What about its average selling price?"
        )


@pytest.mark.asyncio
async def test_production_run_workflow_preserves_contextual_history(
    monkeypatch
):
    import app.orchestrator.graph as graph_module

    from app.orchestrator.nodes import supervisor_node

    captured_histories = []

    async def sql_agent_stub(state):
        captured_histories.append(list(state["messages"]))

        return {
            "tool_result": {
                "query": state["user_message"]
            }
        }

    async def response_stub(state):
        return {
            "messages": [
                AIMessage(content="Test SQL response")
            ],
            "final_response": {
                "answer": "Test SQL response",
                "data": state["tool_result"],
                "metadata": {
                    "agent": "sql_agent",
                    "total_records": 0,
                    "generated_sql": None
                }
            }
        }

    async def unsupported_stub(state):
        return {
            "final_response": {
                "answer": "Unsupported request"
            }
        }

    test_graph = StateGraph(AgentState)

    test_graph.add_node("supervisor", supervisor_node)
    test_graph.add_node("sql_agent", sql_agent_stub)
    test_graph.add_node("response", response_stub)
    test_graph.add_node("unsupported", unsupported_stub)

    test_graph.add_edge(START, "supervisor")

    test_graph.add_conditional_edges(
        "supervisor",
        lambda state: state["next_agent"],
        {
            "sql_agent": "sql_agent",
            "unsupported": "unsupported"
        }
    )

    test_graph.add_edge("sql_agent", "response")
    test_graph.add_edge("response", END)
    test_graph.add_edge("unsupported", END)

    monkeypatch.setattr(graph_module, "workflow", test_graph)
    monkeypatch.setattr(
        graph_module,
        "start_provider_tracking",
        lambda: None
    )
    monkeypatch.setattr(
        graph_module,
        "get_provider_usage",
        lambda: {}
    )

    conversation_id = f"production-memory-{uuid4()}"

    first_result = await graph_module.run_workflow(
        "Which product has the highest revenue?",
        conversation_id
    )

    second_result = await graph_module.run_workflow(
        "What about its average selling price?",
        conversation_id
    )

    assert first_result["response"]["answer"] == "Test SQL response"
    assert second_result["response"]["answer"] == "Test SQL response"

    assert len(captured_histories) == 2

    second_history = captured_histories[1]

    assert len(second_history) == 3

    assert second_history[0].content == (
        "Which product has the highest revenue?"
    )

    assert isinstance(second_history[1], AIMessage)
    assert second_history[1].content == "Test SQL response"

    assert second_history[2].content == (
        "What about its average selling price?"
    )
