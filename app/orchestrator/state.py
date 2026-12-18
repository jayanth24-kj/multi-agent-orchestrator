from typing import Annotated, Any, Optional, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]

    user_message: str
    next_agent: str
    tool_result: Optional[Any]
    final_response: Any
    planned_tasks: Optional[list[dict[str, Any]]]
    task_results: Optional[list[dict[str, Any]]]
    clarification_required: Optional[bool]
    clarification_message: Optional[str]
