"""
RFI Intelligence Copilot — RAG agent (spec section 4.1).

Flow:
  1. Embed the user question with the local all-MiniLM-L6-v2 model.
  2. Cosine-search pgvector for the top-K most relevant chunks.
  3. Assemble a Grok prompt with numbered, source-labelled context and strict
     citation instructions.
  4. Stream Grok's answer token-by-token.

The retrieval half is fully local and always works; only step 4 depends on
Grok. If Grok is unavailable (no credits), we still return the retrieved
citations so the UI shows real sources and a clear message.
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from services import grok_client
from services.embeddings import embed_query
from services.vector_store import similarity_search

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an EPC project document assistant for a data centre construction "
    "project. Answer ONLY from the provided context chunks. For every factual "
    "claim, cite the source using the bracket form [Filename, Page X] exactly as "
    "labelled in the context (use the sheet/row label when there is no page). If "
    "the answer is not in the context, say so plainly — do not invent facts."
)


def _citation_label(row: dict) -> str:
    """Human-facing source label, e.g. 'DC-SPEC-UPS-001.pdf, Page 3'."""
    filename = row.get("filename") or "document"
    page = row.get("page_num")
    if page is not None:
        return f"{filename}, Page {page}"
    meta = row.get("metadata") or {}
    if meta.get("sheet"):
        return f"{filename}, Sheet {meta['sheet']}"
    if meta.get("section"):
        return f"{filename}, {meta['section']}"
    return filename


def build_context(rows: list[dict]) -> str:
    """Render retrieved chunks into a numbered, source-labelled context block."""
    blocks = []
    for i, row in enumerate(rows, start=1):
        blocks.append(f"[{i}] ({_citation_label(row)})\n{row['chunk_text'].strip()}")
    return "\n\n".join(blocks)


def build_messages(question: str, context: str) -> list[dict[str, str]]:
    user = (
        f"CONTEXT:\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        "Answer using only the context above, with [Filename, Page X] citations."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user},
    ]


def _citations_payload(rows: list[dict]) -> list[dict]:
    """Compact citation objects for the UI to render as chips."""
    return [
        {
            "index": i,
            "label": _citation_label(row),
            "filename": row.get("filename"),
            "page_num": row.get("page_num"),
            "doc_type": row.get("doc_type"),
            "similarity": round(float(row.get("similarity") or 0.0), 3),
        }
        for i, row in enumerate(rows, start=1)
    ]


async def retrieve(
    db: AsyncSession, question: str, project_id: str | None, top_k: int | None = None
) -> list[dict]:
    """Embed the question and return the top-K retrieved chunk rows.

    Embedding is CPU-bound (and the first call loads the model), so it runs in a
    thread to keep the FastAPI event loop responsive.
    """
    import asyncio

    loop = asyncio.get_running_loop()
    query_vec = await loop.run_in_executor(None, embed_query, question)
    return await similarity_search(
        db,
        query_vec,
        top_k=top_k or settings.max_retrieval_chunks,
        project_id=project_id,
    )


async def answer_stream(
    db: AsyncSession, question: str, project_id: str | None = None
) -> AsyncIterator[dict]:
    """Async generator of SSE events for a single question.

    Event shapes (JSON payloads):
      {"type": "citations", "citations": [...]}   emitted once, up front
      {"type": "token", "text": "..."}            zero-or-more, streamed answer
      {"type": "error", "message": "..."}         if Grok is unavailable
      {"type": "done", "answer": "<full text>"}   emitted once, at the end
    """
    rows = await retrieve(db, question, project_id)
    yield {"type": "citations", "citations": _citations_payload(rows)}

    if not rows:
        msg = "No indexed documents matched this question. Ingest documents first."
        yield {"type": "token", "text": msg}
        yield {"type": "done", "answer": msg}
        return

    messages = build_messages(question, build_context(rows))

    # The openai SDK is blocking; run the streaming loop in a worker thread and
    # hand deltas back through an asyncio queue so the event loop stays free.
    import asyncio

    queue: asyncio.Queue = asyncio.Queue()
    loop = asyncio.get_running_loop()
    _SENTINEL = object()

    def _produce() -> None:
        try:
            for delta in grok_client.stream_chat(messages):
                loop.call_soon_threadsafe(queue.put_nowait, ("token", delta))
        except grok_client.GrokUnavailable as exc:
            loop.call_soon_threadsafe(queue.put_nowait, ("error", str(exc)))
        except Exception as exc:  # noqa: BLE001 - surface unexpected failures
            logger.exception("RAG streaming failed")
            loop.call_soon_threadsafe(queue.put_nowait, ("error", str(exc)))
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, ("__done__", _SENTINEL))

    task = loop.run_in_executor(None, _produce)

    parts: list[str] = []
    while True:
        kind, value = await queue.get()
        if kind == "__done__":
            break
        if kind == "token":
            parts.append(value)
            yield {"type": "token", "text": value}
        elif kind == "error":
            yield {"type": "error", "message": value}

    await task
    yield {"type": "done", "answer": "".join(parts)}
