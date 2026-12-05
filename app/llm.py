"""Calls any OpenAI-compatible chat API (Gemini, Groq, Ollama), with one fallback."""
import logging

import httpx

from app.config import get_settings

log = logging.getLogger("rag.llm")


class LLMError(RuntimeError):
    pass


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
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            log.warning("%s failed: %s", model, exc)
    raise LLMError("All configured LLM providers failed")
