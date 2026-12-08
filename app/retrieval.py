"""Hybrid search: vector similarity + keyword search, merged by reciprocal rank fusion.

Keyword search matters here because users type exact scheme names ("Sambal", "Ladli").
"""
from dataclasses import dataclass

from app import db, embeddings
from app.config import get_settings

CANDIDATES = 20
RRF_K = 60

_COLUMNS = """c.id, c.content, c.page, c.scheme_name, c.state, d.title, d.source_url, d.verified_on,
              1 - (c.embedding <=> %(vec)s) AS similarity"""

_FILTER = """d.embed_model = %(model)s
             AND (%(state)s::text IS NULL OR lower(c.state) = lower(%(state)s::text))
             AND (%(scheme)s::text IS NULL OR lower(c.scheme_name) = lower(%(scheme)s::text))"""

VECTOR_SQL = f"""
SELECT {_COLUMNS} FROM rag.chunks c JOIN rag.documents d ON d.id = c.document_id
WHERE {_FILTER}
ORDER BY c.embedding <=> %(vec)s LIMIT %(n)s
"""

# plainto_tsquery ANDs every word, which is too strict for questions, so OR them.
KEYWORD_SQL = f"""
WITH q AS (SELECT replace(plainto_tsquery('english', %(text)s)::text, '&', '|')::tsquery AS query)
SELECT {_COLUMNS} FROM rag.chunks c JOIN rag.documents d ON d.id = c.document_id, q
WHERE {_FILTER} AND c.tsv @@ q.query
ORDER BY ts_rank_cd(c.tsv, q.query) DESC, c.id LIMIT %(n)s
"""


@dataclass
class Chunk:
    id: int
    content: str
    page: int | None
    scheme_name: str
    state: str
    title: str
    source_url: str
    verified_on: object
    similarity: float


def fuse(rankings: list[list[Chunk]], top_k: int) -> list[Chunk]:
    scores: dict[int, float] = {}
    by_id: dict[int, Chunk] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1 / (RRF_K + rank)
            by_id[chunk.id] = chunk
    best = sorted(scores, key=lambda i: (-scores[i], i))[:top_k]
    return [by_id[i] for i in best]


def search(
    query: str,
    top_k: int | None = None,
    scheme_name: str | None = None,
    state: str | None = None,
) -> list[Chunk]:
    """Return the best chunks, or [] when nothing is similar enough to the query."""
    s = get_settings()
    params = {
        "vec": embeddings.embed_query(query),
        "text": query,
        "model": s.embed_model,
        "scheme": scheme_name,
        "state": state,
        "n": CANDIDATES,
    }
    with db.connect() as conn:
        # Without this, HNSW + WHERE filters can silently return too few rows.
        conn.execute("SET LOCAL hnsw.iterative_scan = strict_order")
        vector_hits = [Chunk(*r) for r in conn.execute(VECTOR_SQL, params).fetchall()]
        keyword_hits = [Chunk(*r) for r in conn.execute(KEYWORD_SQL, params).fetchall()]

    if not vector_hits or vector_hits[0].similarity < s.min_similarity:
        return []
    return fuse([vector_hits, keyword_hits], top_k or s.top_k)
