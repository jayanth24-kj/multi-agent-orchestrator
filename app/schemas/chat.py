
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):

    message: str = Field(
        min_length=1,
        max_length=2000,
        description="User's message",
        examples=["Which product has the highest revenue?"]
    )

    conversation_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        max_length=100,
        description="Unique conversation ID used to maintain chat history"
    )

    @field_validator("conversation_id")
    @classmethod
    def validate_conversation_id(cls, value: str) -> str:

        value = value.strip()

        if not value:
            raise ValueError("Conversation ID cannot be empty")

        return value


class ChatResponse(BaseModel):

    user_message: str = Field(
        description="Original user message"
    )

    conversation_id: str = Field(
        description="Conversation identifier"
    )

    response: dict[str, Any] = Field(
        description="Agent response containing answer, data, and metadata"
    )

    provider_usage: dict[str, str] = Field(
        description="LLM providers used by the agents"
    )

    status: Literal["success", "error"] = Field(
        description="Workflow execution status"
    )
