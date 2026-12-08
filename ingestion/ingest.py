"""Load documents listed in a CSV into the vector database.

    python -m ingestion.ingest                      # data/sources.csv
    python -m ingestion.ingest --sources FILE.csv
    python -m ingestion.ingest --dry-run            # extract and chunk only, no database
"""
import argparse
import csv
import hashlib
import sys
from pathlib import Path

from app import db, embeddings
from app.config import get_settings
from ingestion import extract
from ingestion.chunk import chunk
from ingestion.clean import clean, mostly_english


def build_chunks(pages) -> list[tuple[int | None, str]]:
    out = []
    for page, raw in pages:
        text = clean(raw)
        if len(text) < 50:
            if page:
                print(f"    page {page}: almost no text (scanned image?), skipped")
            continue
        if not mostly_english(text):
            print(f"    page {page or '-'}: not English, skipped")
            continue
        out.extend((page, piece) for piece in chunk(text))
    return out


def ingest_one(row: dict, base_dir: Path, dry_run: bool) -> str:
    row = {k: (v or "").strip() for k, v in row.items() if k}
    for field in ("scheme_name", "title", "source_url"):
        if not row.get(field):
            raise ValueError(f"missing '{field}'")
    if not row["source_url"].startswith(("http://", "https://")):
        raise ValueError("source_url must be an http(s) link")

    state = row.get("state") or "Madhya Pradesh"  # older CSV files have no state column
    file = row.get("file", "")
    chunks = build_chunks(extract.load(file, row["source_url"], base_dir))
    if not chunks:
        raise ValueError("no usable text (scanned, Hindi, or JavaScript-only page)")
    if dry_run:
        return f"{len(chunks)} chunks (dry run)"

    model = get_settings().embed_model
    doc_key = file or row["source_url"]
    verified_on = row.get("verified_on") or None
    meta = [state, row["scheme_name"], row["title"], row["source_url"], verified_on, model]
    content_hash = hashlib.sha256(repr((meta, chunks)).encode()).hexdigest()

    with db.connect() as conn:
        old = conn.execute(
            "SELECT content_hash FROM rag.documents WHERE doc_key = %s", (doc_key,)
        ).fetchone()
    if old and old[0] == content_hash:
        return "unchanged"

    vectors = embeddings.embed_passages([f"{row['scheme_name']}\n{text}" for _, text in chunks])

    # One transaction: a failure leaves the previous version in place.
    with db.connect() as conn:
        conn.execute("DELETE FROM rag.documents WHERE doc_key = %s", (doc_key,))
        doc_id = conn.execute(
            """INSERT INTO rag.documents
               (doc_key, title, scheme_name, state, source_url, verified_on, content_hash, embed_model)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (doc_key, row["title"], row["scheme_name"], state, row["source_url"],
             verified_on, content_hash, model),
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO rag.chunks
                   (document_id, chunk_index, page, scheme_name, state, content, embedding)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [(doc_id, i, page, row["scheme_name"], state, text, vec)
                 for i, ((page, text), vec) in enumerate(zip(chunks, vectors, strict=True))],
            )
    return f"{len(chunks)} chunks stored"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", default="data/sources.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    sources = Path(args.sources)
    with sources.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        print(f"No documents listed in {sources}. Add rows first (see README).")
        return 1
    if not args.dry_run:
        db.init_schema()

    failed = 0
    for row in rows:
        print(f"- {row.get('title')}")
        try:
            print(f"    {ingest_one(row, sources.parent, args.dry_run)}")
        except Exception as exc:  # keep going; report at the end
            failed += 1
            print(f"    FAILED: {exc}")
    print(f"Done: {len(rows) - failed} ok, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
