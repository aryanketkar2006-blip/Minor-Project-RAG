"""Structured scheme data for the website cards. No LLM is used here."""
import re
from pathlib import Path

from app import db, retrieval, rules
from app.config import get_settings
from app.schemas import Recommendation, SchemeCard, SchemeDetail

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

LIST_SQL = """
SELECT d.id, d.scheme_name, d.state, d.title, d.source_url, d.verified_on, c.content, d.doc_key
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


_SKIP_LINE = re.compile(
    r"^\s*(source note|these are english notes|not an official|scheme\s*:|state\s*:|scheme type\s*:|"
    r"implementing (department|agency)\s*:|last research checked|official )", re.IGNORECASE)


def _summary(content: str) -> str:
    secs = split_sections(content or "")
    if secs.get("about"):
        return shorten(secs["about"], 220)
    lines = [ln.strip() for ln in (content or "").splitlines() if ln.strip()]
    for i, line in enumerate(lines):
        if not _SKIP_LINE.match(line) and not line.lower().startswith("benefit"):
            # the first line of a note is only the title: prefer who the scheme is for
            if i == 0 and secs.get("eligibility"):
                return shorten("Who can get it: " + secs["eligibility"], 220)
            return shorten(line, 220)
    return shorten(content, 220)


def _benefit(content: str) -> str:
    sec = split_sections(content or "").get("benefit")
    if sec:
        return shorten(sec, 160)
    m = _BENEFIT.search(content or "")
    return shorten(m.group(1) if m else content, 160)


def _card(row) -> SchemeCard:
    sid, name, state, title, url, verified, content, doc_key = row
    tags = rules.tags_for(doc_key)
    return SchemeCard(
        govt_type=tags.get("govt_type"), category=tags.get("category"), employment=tags.get("employment"),
        id=sid,
        scheme_name=name,
        state=state,
        title=title,
        url=url,
        verified_on=str(verified) if verified else None,
        benefit=_benefit(content),
        summary=_summary(content),
    )


def list_schemes(state: str | None = None, q: str | None = None, govt_type: str | None = None,
                 category: str | None = None, employment: str | None = None,
                 gender: str | None = None, max_income: float | None = None) -> list[SchemeCard]:
    params = {
        "model": get_settings().embed_model,
        "state": state or None,
        "q": q or None,
        "qp": f"%{q}%" if q else None,
    }
    with db.connect() as conn:
        rows = conn.execute(LIST_SQL, params).fetchall()
    return [_card(r) for r in rows
            if rules.passes_filters(r[7], govt_type, category, employment, gender, max_income)]


def list_filters() -> dict:
    tags = rules.load_tags().values()
    uniq = lambda k: sorted({t[k] for t in tags if t.get(k)})  # noqa: E731
    return {"states": [{"state": s, "schemes": n} for s, n in list_states()],
            "categories": uniq("category"), "govt_types": uniq("govt_type"),
            "employments": uniq("employment")}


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


DETAIL_SQL = """
SELECT d.id, d.scheme_name, d.state, d.title, d.source_url, d.verified_on, d.doc_key
FROM rag.documents d WHERE d.id = %s
"""
CHUNKS_SQL = "SELECT content FROM rag.chunks WHERE document_id = %s ORDER BY chunk_index"

_ALIAS = {
    "about": "about", "what it is": "about", "objective": "about", "aim": "about", "history": "about",
    "benefit": "benefit", "benefits": "benefit",
    "eligibility": "eligibility", "who can get it": "eligibility", "who it is for": "eligibility",
    "who can apply": "eligibility", "who is covered": "eligibility", "who is not eligible": "eligibility",
    "documents": "documents", "document": "documents", "documents required": "documents",
    "applicants should prepare": "documents",
    "how to apply": "how_to_apply", "application process": "how_to_apply", "how to register": "how_to_apply",
    "how to get the card": "how_to_apply", "how to access": "how_to_apply",
    "related": "related",
    "common questions in plain words": "faq", "plain words": "faq",
}
# labels that close the current section (their text stays in full_text)
_END = {
    "source note", "helpline", "last date", "dates", "department", "state", "scheme", "scheme type",
    "last research checked", "implementing department", "implementing agency", "current status and data quality",
    "source urls", "official sources", "official contact", "official portal", "official portals",
    "payment and status",
}
_HEAD_RE = re.compile(r"^([A-Za-z][A-Za-z /&'-]*?)\s*(\([^)]*\))?\s*(:|$)\s*(.*)$")


def _heading(line: str):
    s = re.sub(r"^\d+\.\s*", "", re.sub(r"^[-\u2022]\s*", "", line.strip()))
    m = _HEAD_RE.match(s)
    if not m:
        return None
    label, has_colon, rest = m.group(1).strip().lower(), m.group(3) == ":", m.group(4).strip()
    if not has_colon and not s.isupper():
        return None  # a heading without a colon must be written in capitals
    for lab in (label, label.split(" / ")[0].strip()):
        if lab in _ALIAS:
            if lab == "who is not eligible" and rest:
                rest = "Who is not eligible: " + rest
            return _ALIAS[lab], rest
        if lab in _END:
            return None, rest
    if not has_colon:
        return None, rest  # unknown all-caps heading: ends the section
    return "", ""  # not a heading


def split_sections(text: str) -> dict[str, str]:
    """Split a scheme note into labelled sections. Sections that are not found are left out."""
    out: dict[str, list[str]] = {}
    current = None
    for line in (text or "").splitlines():
        h = _heading(line)
        if h is not None and h[0] != "":
            current = h[0]
            if current:
                out.setdefault(current, [])
                if h[1]:
                    out[current].append(h[1])
            continue
        if current:
            out[current].append(line.rstrip())
    return {k: "\n".join(v).strip() for k, v in out.items() if "\n".join(v).strip()}


def _full_text(doc_key: str, chunks: list[str]) -> str:
    path = DATA_DIR / doc_key
    try:
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    except OSError:
        pass
    return "\n\n".join(chunks).strip()  # fallback: chunks overlap a little


def get_scheme(scheme_id: int) -> SchemeDetail | None:
    with db.connect() as conn:
        row = conn.execute(DETAIL_SQL, (scheme_id,)).fetchone()
        if not row:
            return None
        chunks = [r[0] for r in conn.execute(CHUNKS_SQL, (scheme_id,)).fetchall()]
    sid, name, state, title, url, verified, doc_key = row
    full = _full_text(doc_key, chunks)
    sections = split_sections(full)
    card = _card((sid, name, state, title, url, verified, full, doc_key))
    return SchemeDetail(**card.model_dump(), sections=sections, full_text=full)


def recommend(profile: dict, state: str | None, top_k: int) -> list[Recommendation]:
    state = state or profile.get("state") or None
    cards = {(c.state, c.scheme_name): c for c in list_schemes(state)}
    with db.connect() as conn:
        keys = dict(conn.execute("SELECT id, doc_key FROM rag.documents WHERE embed_model = %s",
                                 (get_settings().embed_model,)).fetchall())
    verdict = {}
    for k, c in cards.items():
        dk = keys.get(c.id, "")
        v = rules.check(rules.rule_for(dk), profile)
        need = rules.statuses_needed(dk)
        if v != "fail" and need:
            sv = rules.status_verdict(need, profile)
            v = "fail" if sv == "fail" else ("check" if sv == "unknown" else v)
        verdict[k] = v
    chunks = retrieval.search(profile_to_query(profile), top_k=60, state=state)
    out: list[Recommendation] = []
    seen = set()
    for ch in chunks:
        key = (ch.state, ch.scheme_name)
        if key in seen or key not in cards or verdict[key] == "fail":
            continue
        seen.add(key)
        out.append(Recommendation(**cards[key].model_dump(), why=shorten(ch.content, 220),
                                  match="profile", eligibility=verdict[key]))
    out.sort(key=lambda r: r.eligibility != "likely")  # stable: sure matches first, text order kept
    out = out[:top_k]
    if state and len(out) < top_k:  # pad with the state's other schemes that pass the rules
        for key, c in cards.items():
            if key in seen or verdict[key] == "fail":
                continue
            out.append(Recommendation(**c.model_dump(), why=c.summary, match="state", eligibility=verdict[key]))
            if len(out) >= top_k:
                break
    return out
