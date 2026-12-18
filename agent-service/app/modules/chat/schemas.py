from pydantic import Field, AliasChoices
from typing import Any
from app.common.schemas import BaseSchema
from uuid import UUID

class ChatRequest(BaseSchema):
    thread_id: UUID
    message: str = Field(min_length=1,
                         validation_alias=AliasChoices("message", "messages"))
    decision: dict[str, Any] | None = None

