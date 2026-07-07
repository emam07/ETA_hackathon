"""
Local sentence-transformer embeddings (spec section 3.2).

Model: all-MiniLM-L6-v2 → 384-dim vectors, cosine space.

The model is loaded ONCE per process (lazy singleton) and reused for every
task — never re-loaded per document. The Celery worker also warms it at
startup via a worker signal (see celery_app.py) so the first ingest task does
not pay the load cost.
"""
from __future__ import annotations

from threading import Lock

from config import settings

EMBEDDING_DIM = 384  # all-MiniLM-L6-v2 output dimension

_model = None
_lock = Lock()


def get_model():
    """Return the process-wide SentenceTransformer, loading it on first use."""
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                # Imported lazily so the FastAPI process (which only sends
                # tasks) never pays the heavy import unless it embeds directly.
                from sentence_transformers import SentenceTransformer

                _model = SentenceTransformer(settings.embedding_model)
    return _model


def embed_texts(texts: list[str], batch_size: int = 64) -> list[list[float]]:
    """Embed a batch of chunk texts. Normalised so a dot product == cosine sim."""
    if not texts:
        return []
    model = get_model()
    vectors = model.encode(
        texts,
        batch_size=batch_size,
        normalize_embeddings=True,
        show_progress_bar=False,
        convert_to_numpy=True,
    )
    return [v.tolist() for v in vectors]


def embed_query(text: str) -> list[float]:
    """Embed a single query string → one 384-dim vector."""
    return embed_texts([text])[0]
