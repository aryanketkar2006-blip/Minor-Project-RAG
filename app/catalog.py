"""Structured scheme data for the website cards. No LLM is used here."""
import re

from app import db, retrieval
from app.config import get_settings
from app.schemas import Recommendation, SchemeCard

LIST_SQL = """
SELECT d.id, d.scheme_name, d.state, d.title, d.source_url, d.verified_on, c.content
FROM rag.documents d
LEFT JOIN LATERAL (
    SELECT content FROM rag.chunks WHERE document_id = d.id ORDER BY chunk_index LIMIT 1
) c ON true
WHERE d.embed_model = %(model)s
  AND (%(state)s::text IS NULL OR lower(d.state) = lower(%(state)s::text))
  AND (%(q)s::text IS NULL OR d.scheme_name ILIKE %(qp)s OR d.title ILIKE %(qp)s OR c.content ILIKE %(qp)s)
ORDER BY d.state, d.scheme_name
"""

STATES_SQL = """
SELECT state, count(*) FROM rag.documents WHERE embed_model = %s GROUP BY state ORDER BY state
"""

_BENEFIT = re.compile(r"Benefits?:\s*(.+)", re.IGNORECASE | re.DOTALL)


def shorten(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "..."


def _summary(content: str) -> str:
    for line in (content or "").splitlines():
        line = line.strip()
        if line and not line.lower().startswith(("source note", "benefit")):
            return shorten(line, 220)
    return shorten(content, 220)


def _benefit(content: str) -> str:
    m = _BENEFIT.search(content or "")
    return shorten(m.group(1) if m else content, 160)


def _card(row) -> SchemeCard:
    sid, name, state, title, url, verified, content = row
    return SchemeCard(
        id=sid,
        scheme_name=name,
        state=state,
        title=title,
        url=url,
        verified_on=str(verified) if verified else None,
        benefit=_benefit(content),
        summary=_summary(content),
    )


def list_schemes(state: str | None = None, q: str | None = None) -> list[SchemeCard]:
    params = {
        "model": get_settings().embed_model,
        "state": state or None,
        "q": q or None,
        "qp": f"%{q}%" if q else None,
    }
    with db.connect() as conn:
        rows = conn.execute(LIST_SQL, params).fetchall()
    return [_card(r) for r in rows]


def list_states() -> list[tuple[str, int]]:
    with db.connect() as conn:
        rows = conn.execute(STATES_SQL, (get_settings().embed_model,)).fetchall()
    return [(s, n) for s, n in rows]


def profile_to_query(profile: dict) -> str:
    p = {k: v for k, v in profile.items() if v not in (None, "")}
    p.pop("state", None)
    bits = []
    if "gender" in p:
        bits.append(str(p.pop("gender")))
    if "age" in p:
        bits.append(f"aged {p.pop('age')}")
    if "category" in p:
        bits.append(f"{p.pop('category')} category")
    if "occupation" in p:
        bits.append(str(p.pop("occupation")))
    if p.pop("disability", False) is True:
        bits.append("person with disability")
    if p.pop("bpl", False) is True:
        bits.append("BPL poor family")
    if "annual_income" in p:
        bits.append(f"annual family income Rs {p.pop('annual_income')}")
    for k, v in p.items():
        if v is True:
            bits.append(k.replace("_", " "))
        elif v is not False:
            bits.append(f"{k.replace('_', ' ')} {v}")
    return "Government schemes, benefits and eligibility for " + (", ".join(bits) or "a citizen")


def recommend(profile: dict, state: str | None, top_k: int) -> list[Recommendation]:
    state = state or profile.get("state") or None
    cards = {(c.state, c.scheme_name): c for c in list_schemes(state)}
    chunks = retrieval.search(profile_to_query(profile), top_k=40, state=state)
    out: list[Recommendation] = []
    seen = set()
    for ch in chunks:
        key = (ch.state, ch.scheme_name)
        if key in seen or key not in cards:
            continue
        seen.add(key)
        out.append(Recommendation(**cards[key].model_dump(), why=shorten(ch.content, 220), match="profile"))
        if len(out) >= top_k:
            break
    if not out and state:  # nothing close: show the state's schemes instead of an empty page
        out = [Recommendation(**c.model_dump(), why=c.summary, match="state") for c in list(cards.values())[:top_k]]
    return out
