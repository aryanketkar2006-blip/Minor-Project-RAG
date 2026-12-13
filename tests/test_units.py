"""Fast tests: no database, model download or API key needed."""
from fastapi.testclient import TestClient

from app import llm, main, rag, retrieval
from app.config import get_settings
from app.schemas import ChatRequest, Message
from ingestion.chunk import chunk
from ingestion.clean import clean, mostly_english


def make_chunk(i):
    return retrieval.Chunk(i, f"text {i}", 1, "S", "Madhya Pradesh", "T", "https://example.com", None, 0.9)


def test_chunk_respects_size_and_keeps_every_word():
    words = [f"w{i}" for i in range(1000)]
    text = "\n".join(" ".join(words[i : i + 30]) for i in range(0, 1000, 30))
    chunks = chunk(text, max_words=100, overlap=20)
    assert all(len(c.split()) <= 100 for c in chunks)
    assert set(words) == {w for c in chunks for w in c.split()}


def test_clean_and_language_filter():
    assert clean("eligi-\nbility   rules") == "eligibility rules"
    assert mostly_english("Eligibility rules")
    assert not mostly_english("पात्रता की जाँच करें")


def test_citations_are_renumbered_and_invalid_ones_dropped():
    text, sources = rag.apply_citations("A [3]. B [9]. C [1, 3].", [make_chunk(i) for i in (1, 2, 3)])
    assert text == "A [1]. B . C [2][1]."
    assert [s.snippet for s in sources] == ["text 3", "text 1"]


def test_follow_up_uses_previous_question():
    history = [Message(role="user", content="Tell me about Ladli Behna")]
    assert "Ladli Behna" in rag.retrieval_query("documents needed?", history)


def test_refuses_without_calling_llm_when_nothing_found(monkeypatch):
    monkeypatch.setattr(retrieval, "search", lambda *a, **k: [])
    monkeypatch.setattr(llm, "complete", lambda m: (_ for _ in ()).throw(AssertionError))
    assert rag.answer(ChatRequest(question="anything")).grounded is False


def test_uncited_or_not_found_answers_are_not_grounded(monkeypatch):
    monkeypatch.setattr(retrieval, "search", lambda *a, **k: [make_chunk(1)])
    for reply in ("NOT_FOUND", "You get 5000 rupees."):
        monkeypatch.setattr(llm, "complete", lambda m, r=reply: r)
        assert rag.answer(ChatRequest(question="anything")).grounded is False


def test_api_key_and_language(monkeypatch):
    monkeypatch.setattr(get_settings(), "rag_api_key", "secret")
    monkeypatch.setattr(retrieval, "search", lambda *a, **k: [])
    client = TestClient(main.app)
    body = {"question": "hello there"}
    ok = {"X-API-Key": "secret"}
    assert client.post("/v1/chat", json=body).status_code == 401
    assert client.post("/v1/chat", json=body, headers=ok).status_code == 200
    assert client.post("/v1/chat", json={**body, "language": "fr"}, headers=ok).status_code == 422


def test_state_is_passed_to_search_and_returned_in_sources(monkeypatch):
    seen = {}

    def fake_search(query, **kwargs):
        seen.update(kwargs)
        return [make_chunk(1)]

    monkeypatch.setattr(retrieval, "search", fake_search)
    monkeypatch.setattr(llm, "complete", lambda m: "Answer [1].")
    result = rag.answer(ChatRequest(question="anything", state="Gujarat"))
    assert seen["state"] == "Gujarat"
    assert result.sources[0].state == "Madhya Pradesh"


def test_detect_language_and_not_found_text():
    from app import prompts, rag

    assert rag.detect_language("लाडकी बहीण योजना कितना देती है", "auto") == "hi"
    assert rag.detect_language("વહાલી દીકરી યોજના", "auto") == "gu"
    assert rag.detect_language("How much does it pay?", "auto") == "en"
    assert rag.detect_language("How much?", "mr") == "mr"
    assert rag._not_found("hi").answer == prompts.NOT_FOUND_BY_LANGUAGE["hi"]
    assert rag._not_found("en").answer == prompts.NOT_FOUND
    assert rag.NON_LATIN.search("योजना") and not rag.NON_LATIN.search("Ladki Bahin ₹1,500")
