# API contract (for the Spring Boot backend)

Only the backend calls this service. The frontend never does.
Every `/v1/*` request needs the header `X-API-Key: <RAG_API_KEY>`.
Interactive docs while running: http://localhost:8000/docs

## POST /v1/chat

Request:
```json
{
  "question": "What documents are needed?",
  "history": [
    {"role": "user", "content": "Tell me about the demo scheme"},
    {"role": "assistant", "content": "..."}
  ],
  "scheme_name": null,
  "language": "en"
}
```
- The backend stores conversations and sends the recent messages as `history`, oldest first (max 50 items, 4000 characters each; only the last 6 are used).
- Trim longer stored answers before sending them.
- `state` (optional, e.g. `"Madhya Pradesh"`, `"Gujarat"`) limits the search to one state. Omit it to search all states. Always send it once the website has a state selector.
- `scheme_name` (optional) limits the search to one scheme, e.g. on a scheme details page. It must match the ingested name (case does not matter).
- `question`: 2 to 1000 characters.

Response:
```json
{
  "answer": "You need a demo identity card [1].",
  "sources": [
    {"id": 1, "scheme_name": "...", "state": "...", "title": "...", "url": "https://...",
     "page": null, "verified_on": null, "snippet": "..."}
  ],
  "grounded": true
}
```
`grounded: false` means no verified answer was found (`sources` is empty).

## POST /v1/search
`{"query": "...", "scheme_name": null, "state": null, "top_k": 5}` returns a list of sources. No LLM call.

## GET /health
`{"status": "ok", "chunks": 123}`. No key needed.

## Errors
401 wrong key, 422 invalid input, 503 model or database unavailable (retry later),
500 server not configured or unexpected failure. Use a timeout of at least 130 seconds
(two LLM providers, 60 seconds each).
