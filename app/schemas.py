from typing import Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    history: list[Message] = Field(default_factory=list, max_length=50)
    scheme_name: str | None = None
    state: str | None = None  # e.g. "Madhya Pradesh"; omit to search every state
    language: Literal["auto", "en", "hi", "mr", "gu"] = "auto"  # auto = same language as the question


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    scheme_name: str | None = None
    state: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)


class Source(BaseModel):
    id: int
    scheme_name: str
    state: str
    title: str
    url: str
    page: int | None
    verified_on: str | None
    snippet: str


class ChatResponse(BaseModel):
    answer: str
    sources: list[Source]
    grounded: bool  # False = no verified answer; show it differently in the UI
