"""
pgvector CRUD + cosine similarity search (spec section 3.2).

Embeddings are stored normalised, so cosine similarity == 1 - cosine_distance,
where cosine_distance is pgvector's ``<=>`` operator. Both an async helper (for
the FastAPI RAG path in Phase 3) and a sync helper (for scripts/test_ingestion)
are provided; they share one SQL shape.
"""
from __future__ import annotations

from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession

# Returns chunk text, page, source filename/doc_type and a cosine similarity in
# [−1, 1] (1 == identical direction). Higher is more relevant.
_SEARCH_SQL = """
    SELECT
        c.id::text            AS chunk_id,
        c.chunk_text          AS chunk_text,
        c.page_num            AS page_num,
        c.metadata            AS metadata,
        d.filename            AS filename,
        d.doc_type            AS doc_type,
        1 - (c.embedding <=> :query_vec) AS similarity
    FROM chunks c
    JOIN documents d ON d.id = c.document_id
    {project_filter}
    ORDER BY c.embedding <=> :query_vec
    LIMIT :top_k
"""


def _build_stmt(project_id: str | None):
    project_filter = "WHERE d.project_id = :project_id" if project_id else ""
    sql = _SEARCH_SQL.format(project_filter=project_filter)
    return text(sql).bindparams(bindparam("query_vec", type_=Vector()))


def _rows_to_dicts(result) -> list[dict[str, Any]]:
    return [dict(row) for row in result.mappings().all()]


async def similarity_search(
    db: AsyncSession,
    embedding: list[float],
    top_k: int = 8,
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    """Async cosine search over pgvector — used by the RAG agent (Phase 3)."""
    stmt = _build_stmt(project_id)
    params: dict[str, Any] = {"query_vec": embedding, "top_k": top_k}
    if project_id:
        params["project_id"] = project_id
    result = await db.execute(stmt, params)
    return _rows_to_dicts(result)


def similarity_search_sync(
    conn: Connection,
    embedding: list[float],
    top_k: int = 5,
    project_id: str | None = None,
) -> list[dict[str, Any]]:
    """Sync cosine search — used by scripts/test_ingestion.py."""
    stmt = _build_stmt(project_id)
    params: dict[str, Any] = {"query_vec": embedding, "top_k": top_k}
    if project_id:
        params["project_id"] = project_id
    result = conn.execute(stmt, params)
    return _rows_to_dicts(result)


# Ordered chunk text for a single document — used by the compliance agent to
# assemble the full spec / submittal text (chunk_index preserves reading order).
_DOC_CHUNKS_SQL = """
    SELECT
        c.chunk_text                                   AS chunk_text,
        c.page_num                                     AS page_num,
        (c.metadata ->> 'chunk_index')::int            AS chunk_index
    FROM chunks c
    WHERE c.document_id = :document_id
    ORDER BY chunk_index NULLS LAST, c.page_num NULLS LAST
    LIMIT :limit
"""


async def get_document_chunks(
    db: AsyncSession, document_id: str, limit: int = 60
) -> list[dict[str, Any]]:
    """Return a document's chunks in reading order (compliance agent, Phase 4)."""
    result = await db.execute(
        text(_DOC_CHUNKS_SQL), {"document_id": document_id, "limit": limit}
    )
    return _rows_to_dicts(result)
