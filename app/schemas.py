from typing import Any, Literal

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


class SchemeCard(BaseModel):
    id: int
    scheme_name: str
    state: str
    title: str
    url: str
    verified_on: str | None
    benefit: str   # one short line for the card
    summary: str   # two lines for the card
    govt_type: str | None = None    # "Central" or "State"
    category: str | None = None     # e.g. Agriculture, Education, Health, Women & Child ...
    employment: str | None = None   # Farmer, Student, Unemployed, Worker, Self-employed or Any


class SchemeListResponse(BaseModel):
    total: int
    schemes: list[SchemeCard]


class StateCount(BaseModel):
    state: str
    schemes: int


class RecommendRequest(BaseModel):
    # Any profile fields the form collects. All optional, e.g.
    # {"state": "Haryana", "age": 35, "gender": "female", "annual_income": 90000,
    #  "category": "SC", "occupation": "farmer", "disability": false, "bpl": true}
    profile: dict[str, Any] = Field(default_factory=dict)
    state: str | None = None  # overrides profile["state"]
    top_k: int = Field(default=10, ge=1, le=50)


class Recommendation(SchemeCard):
    why: str  # short text from the scheme note that matched the profile
    match: Literal["profile", "state"]  # "state" = no close match, showing the state's schemes
    # "likely" = every known rule passed; "check" = some rule is unknown or the profile lacks that field
    eligibility: Literal["likely", "check"] = "check"


class RecommendResponse(BaseModel):
    recommendations: list[Recommendation]


class SchemeDetail(SchemeCard):
    sections: dict[str, str]  # about, benefit, eligibility, documents, how_to_apply, related, faq (only those present)
    full_text: str


class FilterOptions(BaseModel):
    states: list[StateCount]
    categories: list[str]
    govt_types: list[str]
    employments: list[str]
