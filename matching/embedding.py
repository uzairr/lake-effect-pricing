"""Shared local EmbeddingGemma encoder for catalog and candidate text."""

from __future__ import annotations

import os
from typing import Any

from sentence_transformers import SentenceTransformer

MODEL_NAME = 'google/embeddinggemma-300m'
EMBEDDING_DIMENSIONS = 768
PROMPT_DOCUMENT = 'Retrieval-document'
PROMPT_QUERY = 'Retrieval-query'

_encoder: SentenceTransformer | None = None


def hf_token() -> str:
    """Return Hugging Face token from env or Django settings."""
    token = (os.environ.get('HF_TOKEN') or '').strip()
    if token:
        return token

    try:
        from django.conf import settings

        return (getattr(settings, 'HF_TOKEN', '') or '').strip()
    except Exception:
        return ''


def _vector_as_list(vector: Any) -> list[float]:
    if isinstance(vector, list):
        return vector
    if hasattr(vector, 'tolist'):
        return vector.tolist()
    return list(vector)


def get_encoder() -> SentenceTransformer:
    """Lazy-load the shared SentenceTransformer instance."""
    global _encoder
    if _encoder is None:
        token = hf_token()
        if not token:
            raise RuntimeError(
                'HF_TOKEN is not configured. Set it in .env before generating embeddings.'
            )
        _encoder = SentenceTransformer(MODEL_NAME, token=token)
    return _encoder


def reset_encoder() -> None:
    """Clear cached encoder (useful in tests)."""
    global _encoder
    _encoder = None


def embed_document(text: str) -> list[float]:
    """Embed client catalog text optimized for document retrieval."""
    vector = get_encoder().encode(text, prompt_name=PROMPT_DOCUMENT)
    return _vector_as_list(vector)


def embed_query(text: str) -> list[float]:
    """Embed scraped competitor text optimized for retrieval queries."""
    vector = get_encoder().encode(text, prompt_name=PROMPT_QUERY)
    return _vector_as_list(vector)


def embed_documents(
    texts: list[str],
    *,
    batch_size: int = 64,
    show_progress_bar: bool = False,
) -> list[list[float]]:
    """Batch-embed client catalog strings."""
    vectors = get_encoder().encode(
        texts,
        batch_size=batch_size,
        prompt_name=PROMPT_DOCUMENT,
        show_progress_bar=show_progress_bar,
    )
    return [_vector_as_list(vector) for vector in vectors]
