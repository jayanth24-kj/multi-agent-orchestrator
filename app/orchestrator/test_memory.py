
import pytest

from langchain_core.messages import HumanMessage, AIMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.graph import StateGraph, START, END

from app.orchestrator.state import AgentState


@pytest.mark.asyncio
async def test_conversation_memory_persists_between_requests(
    tmp_path
):

    checkpoint_db = tmp_path / "test_memory.sqlite"

    graph = StateGraph(AgentState)

    async def memory_node(state: AgentState):
        previous_messages = state["messages"]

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

    async with AsyncSqliteSaver.from_conn_string(
        str(checkpoint_db)
    ) as checkpointer:

        app = graph.compile(checkpointer=checkpointer)

        config = {
            "configurable": {
                "thread_id": "memory-test-001"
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
