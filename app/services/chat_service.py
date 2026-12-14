
import logging

from app.orchestrator.graph import run_workflow


logger = logging.getLogger(__name__)


async def process_chat_message(
    message: str,
    conversation_id: str
) -> dict:

    try:
        workflow_result = await run_workflow(
            message,
            conversation_id
        )

        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": workflow_result["response"],
            "provider_usage": workflow_result["provider_usage"],
            "status": "success"
        }

    except Exception:
        logger.exception(
            "Chat workflow failed for conversation_id=%s",
            conversation_id
        )

        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": {
                "answer": (
                    "Sorry, I couldn't process your request right now. "
                    "Please try again in a moment."
                ),
                "data": None,
                "metadata": {
                    "agent": "error",
                    "total_records": 0,
                    "generated_sql": None
                }
            },
            "provider_usage": {},
            "status": "error"
        }
