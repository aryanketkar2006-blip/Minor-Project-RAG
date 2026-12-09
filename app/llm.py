"""Calls any OpenAI-compatible chat API (Gemini, Groq, Ollama), with one fallback."""
import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("rag.llm")


class LLMError(RuntimeError):
    pass


RETRIES = 2  # extra tries per provider for temporary problems (busy server, timeout)
RETRY_WAIT = 2.0  # seconds, doubled after each failed try


def _temporary(exc: Exception) -> bool:
    """Busy server (429, 5xx) or network trouble: worth trying again. A bad key (401) is not."""
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        return code == 429 or code >= 500
    return isinstance(exc, httpx.TransportError)


def _providers() -> list[tuple[str, str, str]]:
    s = get_settings()
    options = [
        (s.llm_base_url, s.llm_api_key, s.llm_model),
        (s.fallback_base_url, s.fallback_api_key, s.fallback_model),
    ]
    return [o for o in options if all(o)]


def complete(messages: list[dict]) -> str:
    providers = _providers()
    if not providers:
        raise LLMError("No LLM configured: set LLM_API_KEY in .env")
    for base_url, key, model in providers:
        for attempt in range(RETRIES + 1):
            try:
                response = httpx.post(
                    base_url.rstrip("/") + "/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    # Generous limit: reasoning models spend part of it before answering.
                    json={"model": model, "messages": messages, "max_tokens": 2048},
                    timeout=60,
                )
                response.raise_for_status()
                text = response.json()["choices"][0]["message"]["content"]
                if text and text.strip():
                    return text.strip()
                log.warning("%s returned an empty answer", model)
                break
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
                log.warning("%s failed (try %d): %s", model, attempt + 1, exc)
                if attempt < RETRIES and _temporary(exc):
                    time.sleep(RETRY_WAIT * 2**attempt)
                    continue
                break
    raise LLMError("All configured LLM providers failed")
