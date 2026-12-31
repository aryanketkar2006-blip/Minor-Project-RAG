import re

from app import llm, prompts, retrieval, smalltalk
from app.schemas import ChatRequest, ChatResponse, Source

HISTORY_TURNS = 6
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def retrieval_query(question: str, history: list) -> str:
    """Follow-ups like "what documents are needed?" need the previous question for context.

    A cheap heuristic that avoids spending an extra LLM request on query rewriting.
    """
    previous = next((m.content for m in reversed(history) if m.role == "user"), None)
    if previous and len(question.split()) <= 10:
        return f"{previous[:300]} {question}"
    return question


SCRIPTS = {  # first matching script decides the language when the caller sends "auto"
    "hi": re.compile(r"[\u0900-\u097F]"),  # Devanagari (Hindi; Marathi users can send "mr")
    "gu": re.compile(r"[\u0A80-\u0AFF]"),
}
NON_LATIN = re.compile(r"[^\x00-\u024F\u2000-\u206F\u20A0-\u20CF]")


def detect_language(text: str, requested: str) -> str:
    if requested not in ("auto", "en"):  # "en" is the website default, so the question's script decides
        return requested
    for code, pattern in SCRIPTS.items():
        if pattern.search(text):
            return code
    return "en"


def to_english(text: str) -> str:
    """Notes are English, so search with an English question. Falls back to the original on failure."""
    try:
        out = llm.complete([
            {"role": "system", "content": "Translate the user's text into simple English. Keep scheme names. Reply with the translation only."},
            {"role": "user", "content": text},
        ])
        return out.strip() or text
    except llm.LLMError:
        return text


def to_source(number: int, chunk) -> Source:
    return Source(
        id=number,
        scheme_name=chunk.scheme_name,
        state=chunk.state,
        title=chunk.title,
        url=chunk.source_url,
        page=chunk.page,
        verified_on=str(chunk.verified_on) if chunk.verified_on else None,
        snippet=chunk.content[:300],
    )


def apply_citations(answer: str, chunks: list) -> tuple[str, list[Source]]:
    """Keep only sources the answer cites, renumbered 1..n. Drop made-up numbers."""
    order: list[int] = []

    def renumber(match: re.Match) -> str:
        out = ""
        for part in match.group(1).split(","):
            n = int(part)
            if 1 <= n <= len(chunks):
                if n not in order:
                    order.append(n)
                out += f"[{order.index(n) + 1}]"
        return out

    text = CITATION.sub(renumber, answer)
    return text, [to_source(i, chunks[n - 1]) for i, n in enumerate(order, start=1)]


def clean_answer(text: str) -> str:
    """Plain text for the website: no markdown signs, no [n] markers (sources are listed separately)."""
    text = re.sub(r"(?im)^[ \t]*\**answer language\**:?[ \t]*\**[A-Za-z]+\**[ \t]*", "", text)  # leaked prompt line
    text = re.sub(r"(?m)^[ \t]*\*\*([^*\n]+?)\*\*[ \t]*:?[ \t]*$", lambda m: (lambda sentence_end: sentence_end if sentence_end.endswith((".", "\u0964", "?", "!")) else sentence_end + ":")(m.group(1).rstrip(" :")), text)  # bold-only line -> "Title:"
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text, flags=re.S)
    text = text.replace("`", "")
    text = re.sub(r"(?m)^[ \t]*#{1,6}[ \t]*", "", text)  # "## Heading" -> "Heading"
    text = re.sub(r"(?m)^([ \t]*)[*\u2022][ \t]+", r"\1- ", text)  # "* item" -> "- item"
    text = re.sub(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])", r"\1", text)  # *italic* -> italic
    text = CITATION.sub("", text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


GENERIC_NAME_WORDS = {"yojana", "yojna", "scheme", "pradhan", "mantri", "mukhyamantri", "mukhya", "pm", "cm",
                      "the", "of", "for", "and", "a", "state", "government", "govt"}


def followup_scheme(question: str, history: list, state: str | None) -> str | None:
    """A short follow-up ("what documents are needed?") is about the scheme of the previous question.

    Returns that scheme only when the previous question's top results are all one scheme and the
    follow-up alone does not point to a single scheme itself. Otherwise None (normal search).
    """
    previous = next((m.content for m in reversed(history) if m.role == "user"), None)
    if not previous or len(question.split()) > 8 or NON_LATIN.search(previous + question):
        return None
    own = {c.scheme_name for c in retrieval.search(question, top_k=3, state=state)}
    if len(own) == 1:
        return None
    before = retrieval.search(previous[:300], top_k=3, state=state)
    if before:
        top = before[0].scheme_name
        words = [w for w in re.findall(r"[a-z0-9]+", top.lower()) if w not in GENERIC_NAME_WORDS]
        asked = set(re.findall(r"[a-z0-9]+", previous.lower()))
        if words and sum(w in asked for w in words) / len(words) >= 0.6:
            return top  # the previous question names this scheme
    if len(before) >= 2 and len({c.scheme_name for c in before}) == 1:
        return before[0].scheme_name
    return None


def _not_found(language: str = "en") -> ChatResponse:
    text = prompts.NOT_FOUND_BY_LANGUAGE.get(language, prompts.NOT_FOUND)
    return ChatResponse(answer=text, sources=[], grounded=False)


def answer(request: ChatRequest) -> ChatResponse:
    canned = smalltalk.reply(request.question)
    if canned:
        return ChatResponse(answer=canned, sources=[], grounded=False)
    language = detect_language(request.question, request.language)
    query = retrieval_query(request.question, request.history)
    if NON_LATIN.search(query):
        query = to_english(query)
    chunks = []
    if not request.scheme_name:
        locked = followup_scheme(request.question, request.history, request.state)
        if locked:
            chunks = retrieval.search(query, scheme_name=locked, state=request.state)
    if not chunks:  # normal search (also the fallback when the locked search finds nothing)
        chunks = retrieval.search(
            query,
            scheme_name=request.scheme_name,
            state=request.state,
        )
    if not chunks:
        return _not_found(language)

    history = [m.model_dump() for m in request.history[-HISTORY_TURNS:]]
    raw = llm.complete(prompts.build_messages(request.question, history, chunks, language))
    if "NOT_FOUND" in raw or raw.strip(" .*`\"'").upper() in ("NOT_FOUND", "NOT FOUND"):
        return _not_found(language)

    text, sources = apply_citations(raw, chunks)
    # An answer with no valid citation cannot be trusted as sourced.
    if not sources:
        return _not_found(language)
    seen_cards, unique = set(), []
    for s in sources:  # the [n] markers are gone from the answer, so chunks of one scheme can share a card
        key = (s.scheme_name, s.state)
        if key not in seen_cards:
            seen_cards.add(key)
            unique.append(s.model_copy(update={"id": len(unique) + 1}))
    return ChatResponse(answer=clean_answer(text), sources=unique, grounded=True)
