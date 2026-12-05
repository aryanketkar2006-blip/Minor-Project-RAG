# MP Government Schemes Assistant: RAG service

Python + FastAPI service that answers questions about Madhya Pradesh schemes from documents
you add, with citations. English only for now.

```
documents -> extract -> clean -> chunk -> local embeddings -> Postgres (pgvector)
question  -> vector + keyword search -> relevance check -> LLM -> answer with sources
```

| Part | Choice | Cost |
|---|---|---|
| Embeddings | fastembed, `BAAI/bge-small-en-v1.5`, runs on your CPU | free |
| Vector database | Supabase Postgres + pgvector (free plan: 500 MB, pauses after a week of low activity) | free |
| LLM | Gemini free tier; optional Groq or Ollama fallback | free within limits |

Free tiers and model names change. Check your own limits in the provider's dashboard.
Google may use free-tier content to improve its products, so do not send personal data
(Aadhaar, Samagra ID, phone numbers) to the model.

## Setup (Python 3.11 to 3.13)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```
1. Create a free project at supabase.com and put the **Session pooler** string in `DATABASE_URL`.
2. Get a free key at aistudio.google.com and put it in `LLM_API_KEY`.
3. Set `RAG_API_KEY` to a long random string and share it privately with the backend developer.

## Try it with the fictional demo data

```bash
python -m ingestion.ingest --sources data/demo_sources.csv   # first run downloads the model
python -m eval.evaluate
uvicorn app.main:app --reload
```
Open http://localhost:8000/docs.

Remove the demo before real use (run in the Supabase SQL editor):
```sql
DELETE FROM rag.documents WHERE doc_key = 'demo_scheme.txt';
```

## Add real documents

1. Download official PDFs or save pages into `data/raw/`.
2. Add one row each to `data/sources.csv`:
   `file,scheme_name,title,source_url,verified_on`
   - `file`: path relative to `data/`, e.g. `raw/scheme.pdf`. Leave empty to download `source_url`.
   - `source_url`: the official page users will see as the citation.
   - `verified_on`: date you checked it, `YYYY-MM-DD`.
3. `python -m ingestion.ingest --dry-run`, then run it without `--dry-run`.

Places to start looking (confirm each is current before using it):
- https://cmladlibahna.mp.gov.in (Ladli Behna)
- https://ladlilaxmi.mp.gov.in (Ladli Laxmi)
- https://mmsky.mp.gov.in (Seekho Kamao)
- https://myscheme.gov.in (many schemes; pages may need JavaScript, so save the text yourself)

Limits: scanned PDFs need OCR (not included) and Hindi pages are skipped.
Tables in PDFs can come out jumbled, so check amounts and age limits against the original.
Removing a row from the CSV does not delete it from the database.

## Test and tune

```bash
pytest
python -m eval.evaluate
```
Replace the demo questions in `eval/questions.jsonl` with 30 or more real ones, including
off-topic ones that should be refused. Then tune `MIN_SIMILARITY`: raise it if off-topic
questions get through, lower it if real questions are refused. 0.55 is only a starting guess.

## Adding Hindi later
1. Set `EMBED_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (also 384 dimensions) and re-ingest.
2. Allow Hindi in `ingestion/clean.py`, the `language` field and the system prompt.
3. Change keyword search from the `english` configuration, add OCR if needed, and re-tune.

Backend integration: [docs/API.md](docs/API.md)
