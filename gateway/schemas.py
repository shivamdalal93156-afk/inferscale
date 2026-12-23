from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Message(BaseModel):
    role: Literal["user", "assistant", "system", "developer"]
    content: str = Field(min_length=1, max_length=32000)


class Chat(BaseModel):
    model: str = Field(min_length=1)
    messages: list[Message] = Field(min_length=1, max_length=128)
    stream: Literal[True]
    temperature: float = Field(default=1, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=4096)
    model_config = ConfigDict(extra="allow")
