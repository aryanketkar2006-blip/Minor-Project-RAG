CREATE EXTENSION IF NOT EXISTS vector;

-- Separate schema so Supabase's public REST API does not expose these tables.
CREATE SCHEMA IF NOT EXISTS rag;

CREATE TABLE IF NOT EXISTS rag.documents (
    id           BIGSERIAL PRIMARY KEY,
    doc_key      TEXT NOT NULL UNIQUE,      -- file path or URL
    title        TEXT NOT NULL,
    scheme_name  TEXT NOT NULL,
    state        TEXT NOT NULL DEFAULT 'Madhya Pradesh',
    source_url   TEXT NOT NULL,             -- official link shown as the citation
    verified_on  DATE,                      -- when a person last checked the source
    content_hash TEXT NOT NULL,
    embed_model  TEXT NOT NULL,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS rag.chunks (
    id          BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES rag.documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    page        INT,
    scheme_name TEXT NOT NULL,
    state       TEXT NOT NULL DEFAULT 'Madhya Pradesh',
    content     TEXT NOT NULL,
    embedding   vector(384) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS
                (to_tsvector('english', scheme_name || ' ' || content)) STORED,
    UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON rag.chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON rag.chunks USING gin (tsv);

-- Upgrade for databases created before states were added (safe to run again).
ALTER TABLE rag.documents ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'Madhya Pradesh';
ALTER TABLE rag.chunks    ADD COLUMN IF NOT EXISTS state TEXT NOT NULL DEFAULT 'Madhya Pradesh';
CREATE INDEX IF NOT EXISTS chunks_state_idx ON rag.chunks (state);
