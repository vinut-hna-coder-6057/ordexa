
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_-]+$"
    )

    message: str = Field(
        min_length=1,
        max_length=4000
    )


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    status: str = "success"
    tool_calls: list[dict] = Field(default_factory=list)
    usage: dict | None = None
