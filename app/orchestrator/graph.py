from app.config import settings
from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from app.orchestrator.state import AgentState
from app.llm.provider import (
    start_provider_tracking,
    get_provider_usage
)

from app.orchestrator.nodes import (
    supervisor_node,
    sales_analyst_node,
    region_analyst_node,
    sales_analysis_node,
    sales_analytics_node,
    sql_agent_node,
    parallel_analysis_node,
    response_node,
    unsupported_node
)


CHECKPOINT_DB = settings.DATA_DIR / "checkpoints.sqlite"


workflow = StateGraph(AgentState)

workflow.add_node("supervisor", supervisor_node)
workflow.add_node("sales_analyst", sales_analyst_node)
workflow.add_node("region_analyst", region_analyst_node)
workflow.add_node("sales_analysis", sales_analysis_node)
workflow.add_node("sales_analytics", sales_analytics_node)
workflow.add_node("sql_agent", sql_agent_node)

workflow.add_node(
    "parallel_analysis",
    parallel_analysis_node
)

workflow.add_node("response", response_node)
workflow.add_node("unsupported", unsupported_node)


workflow.add_edge(START, "supervisor")

workflow.add_conditional_edges(
    "supervisor",
    lambda state: state["next_agent"],
    {
        "sales_analyst": "sales_analyst",
        "region_analyst": "region_analyst",
        "sales_analysis": "sales_analysis",
        "sales_analytics": "sales_analytics",
        "sql_agent": "sql_agent",
        "parallel_analysis": "parallel_analysis",
        "unsupported": "unsupported"
    }
)

workflow.add_edge("sales_analyst", "response")
workflow.add_edge("region_analyst", "response")
workflow.add_edge("sales_analysis", "response")
workflow.add_edge("sales_analytics", "response")
workflow.add_edge("sql_agent", "response")
workflow.add_edge("parallel_analysis", "response")

workflow.add_edge("response", END)
workflow.add_edge("unsupported", END)


async def run_workflow(
    user_message: str,
    conversation_id: str = "default"
):

    # Start fresh tracking for this chat request.
    start_provider_tracking()

    async with AsyncSqliteSaver.from_conn_string(
        str(CHECKPOINT_DB)
    ) as checkpointer:

        app_graph = workflow.compile(
            checkpointer=checkpointer
        )

        result = await app_graph.ainvoke(
            {
                "messages": [
                    HumanMessage(content=user_message)
                ],
                "user_message": user_message,
                "next_agent": "",
                "tool_result": None,
                "final_response": {}
            },
            config={
                "configurable": {
                    "thread_id": conversation_id
                }
            }
        )

        return {
            "response": result["final_response"],
            "provider_usage": get_provider_usage()
        }
