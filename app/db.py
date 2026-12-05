from contextlib import contextmanager
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector

from app.config import get_settings

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "db" / "schema.sql"


@contextmanager
def connect():
    """One connection per use. Simple, and enough at project scale."""
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    # prepare_threshold=None keeps this compatible with Supabase's poolers.
    with psycopg.connect(url, prepare_threshold=None, connect_timeout=10) as conn:
        register_vector(conn)
        yield conn


def init_schema() -> None:
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    # Plain connection: the vector type may not exist yet.
    with psycopg.connect(url, prepare_threshold=None) as conn:
        conn.execute(SCHEMA_FILE.read_text())


if __name__ == "__main__":
    init_schema()
    print("Schema ready.")
