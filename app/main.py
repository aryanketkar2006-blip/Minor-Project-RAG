import hmac
import logging

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException

from app import catalog, db, llm, rag, retrieval
from app.config import get_settings
from app.schemas import (
    ChatRequest, ChatResponse, RecommendRequest, RecommendResponse,
    SchemeListResponse, SearchRequest, Source, StateCount,
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("rag")

app = FastAPI(title="MP Government Schemes RAG", version="0.1.0")


def require_api_key(x_api_key: str = Header(default="")) -> None:
    expected = get_settings().rag_api_key
    if not expected:
        raise HTTPException(500, "RAG_API_KEY is not configured")
    if not hmac.compare_digest(x_api_key.encode(), expected.encode()):
        raise HTTPException(401, "Invalid API key")


@app.get("/health")
def health():
    try:
        with db.connect() as conn:
            count = conn.execute("SELECT count(*) FROM rag.chunks").fetchone()[0]
    except Exception:
        log.exception("Health check failed")
        raise HTTPException(503, "Database unavailable")
    return {"status": "ok", "chunks": count}


@app.post("/v1/chat", response_model=ChatResponse, dependencies=[Depends(require_api_key)])
def chat(request: ChatRequest):
    try:
        return rag.answer(request)
    except llm.LLMError as exc:
        log.error("%s", exc)
        raise HTTPException(503, "The AI model is unavailable or rate limited. Try again shortly.")
    except psycopg.Error:
        log.exception("Database error")
        raise HTTPException(503, "Database unavailable")


@app.post("/v1/search", response_model=list[Source], dependencies=[Depends(require_api_key)])
def search(request: SearchRequest):
    """Retrieval only: no LLM quota used. Good for debugging."""
    try:
        chunks = retrieval.search(request.query, request.top_k, request.scheme_name, request.state)
    except psycopg.Error:
        log.exception("Database error")
        raise HTTPException(503, "Database unavailable")
    return [rag.to_source(i, c) for i, c in enumerate(chunks, start=1)]


@app.get("/v1/states", response_model=list[StateCount], dependencies=[Depends(require_api_key)])
def states():
    """States that have schemes, with counts. Use this for the State filter dropdown."""
    try:
        return [StateCount(state=s, schemes=n) for s, n in catalog.list_states()]
    except psycopg.Error:
        log.exception("Database error")
        raise HTTPException(503, "Database unavailable")


@app.get("/v1/schemes", response_model=SchemeListResponse, dependencies=[Depends(require_api_key)])
def schemes(state: str | None = None, q: str | None = None):
    """Scheme cards for the Browse page. Optional ?state=Haryana and ?q=pension."""
    try:
        items = catalog.list_schemes(state, q)
    except psycopg.Error:
        log.exception("Database error")
        raise HTTPException(503, "Database unavailable")
    return SchemeListResponse(total=len(items), schemes=items)


@app.post("/v1/recommend", response_model=RecommendResponse, dependencies=[Depends(require_api_key)])
def recommend(request: RecommendRequest):
    """Possible matches for a user profile. Not a final eligibility check."""
    try:
        recs = catalog.recommend(request.profile, request.state, request.top_k)
    except psycopg.Error:
        log.exception("Database error")
        raise HTTPException(503, "Database unavailable")
    return RecommendResponse(recommendations=recs)
