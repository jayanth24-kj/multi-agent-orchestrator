import logging
import time

from app.config import settings

from langchain_core.messages import HumanMessage
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.orchestrator.state import AgentState

from app.llm.provider import (
    start_provider_tracking,
    get_provider_usage
)

from app.orchestrator.nodes import (
    supervisor_node,
    sales_analyst_node,
    sales_analysis_node,
    sales_analytics_node,
    sql_agent_node,
    parallel_analysis_node,
    planned_analysis_node,
    response_node,
    unsupported_node
)


logger = logging.getLogger(__name__)


CHECKPOINT_DATABASE_URL = settings.CHECKPOINT_DATABASE_URL


# --------------------------------------------------
# WORKFLOW GRAPH
# --------------------------------------------------

workflow = StateGraph(AgentState)

workflow.add_node("supervisor", supervisor_node)
workflow.add_node("sales_analyst", sales_analyst_node)
workflow.add_node("sales_analysis", sales_analysis_node)
workflow.add_node("sales_analytics", sales_analytics_node)
workflow.add_node("sql_agent", sql_agent_node)
workflow.add_node("planned_analysis", planned_analysis_node)

workflow.add_node(
    "parallel_analysis",
    parallel_analysis_node
)

workflow.add_node("response", response_node)
workflow.add_node("unsupported", unsupported_node)


# --------------------------------------------------
# GRAPH EDGES
# --------------------------------------------------

workflow.add_edge(START, "supervisor")

workflow.add_conditional_edges(
    "supervisor",
    lambda state: state["next_agent"],
    {
        "sales_analyst": "sales_analyst",
        "sales_analysis": "sales_analysis",
        "sales_analytics": "sales_analytics",
        "sql_agent": "sql_agent",
        "parallel_analysis": "parallel_analysis",
        "planned_analysis": "planned_analysis",
        "unsupported": "unsupported"
    }
)

workflow.add_edge("sales_analyst", "response")
workflow.add_edge("sales_analysis", "response")
workflow.add_edge("sales_analytics", "response")
workflow.add_edge("sql_agent", "response")
workflow.add_edge("parallel_analysis", "response")
workflow.add_edge("planned_analysis", "response")

workflow.add_edge("response", END)
workflow.add_edge("unsupported", END)


# --------------------------------------------------
# WORKFLOW EXECUTION
# --------------------------------------------------

async def run_workflow(
    user_message: str,
    conversation_id: str = "default"
):

    workflow_start = time.perf_counter()

    logger.info(
        "Workflow started | conversation_id=%s",
        conversation_id
    )

    # Start fresh provider tracking for this request.
    start_provider_tracking()

    try:

        if not CHECKPOINT_DATABASE_URL:
            raise RuntimeError(
                "CHECKPOINT_DATABASE_URL is required for "
                "conversation persistence."
            )

        async with AsyncPostgresSaver.from_conn_string(
            settings.get_checkpoint_connection_string()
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
                    "final_response": {},
                    "planned_tasks": None,
                    "task_results": None,
                    "clarification_required": False,
                    "clarification_message": None
                },
                config={
                    "configurable": {
                        "thread_id": conversation_id
                    }
                }
            )

        execution_time = (
            time.perf_counter() - workflow_start
        )

        selected_agent = result.get(
            "next_agent",
            "unknown"
        )

        provider_usage = get_provider_usage()

        logger.info(
            (
                "Workflow completed | "
                "conversation_id=%s | "
                "agent=%s | "
                "duration=%.3fs | "
                "status=success"
            ),
            conversation_id,
            selected_agent,
            execution_time
        )

        logger.info(
            "Provider usage | conversation_id=%s | usage=%s",
            conversation_id,
            provider_usage
        )

        return {
            "response": result["final_response"],
            "provider_usage": provider_usage
        }

    except Exception as exc:

        execution_time = (
            time.perf_counter() - workflow_start
        )

        logger.error(
            "Workflow failed | conversation_id=%s | duration=%.3fs | error_type=%s",
            conversation_id,
            execution_time,
            type(exc).__name__
        )

        raise
