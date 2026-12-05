"""Local, free embeddings (ONNX on CPU, no GPU or API key needed)."""
from functools import lru_cache

import numpy as np

from app.config import get_settings


@lru_cache
def _model():
    from fastembed import TextEmbedding

    s = get_settings()
    return TextEmbedding(s.embed_model, cache_dir=s.embed_cache_dir)


def embed_passages(texts: list[str]) -> list[np.ndarray]:
    return list(_model().passage_embed(texts))


def embed_query(text: str) -> np.ndarray:
    return next(iter(_model().query_embed(text)))
