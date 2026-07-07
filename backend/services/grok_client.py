"""
xAI Grok API wrapper (spec section 3.2).

Grok exposes an OpenAI-compatible REST API, so we use the `openai` SDK
pointed at the xAI base URL. This module provides:

  * ``get_client()``     — cached OpenAI client pointed at the xAI base URL.
  * ``chat()``           — one-shot completion, returns the full text.
  * ``stream_chat()``    — generator yielding text deltas for SSE streaming.
  * ``GrokUnavailable``  — raised when the API is unreachable / unauthorised
                            (e.g. the team has no credits yet, HTTP 403). The
                            agents catch this so retrieval still works and the
                            UI degrades gracefully instead of 500-ing.

Both call helpers are synchronous (the openai SDK's blocking client). The RAG
path calls them from a worker thread so the FastAPI event loop is never blocked
(see ``rag_agent.answer_stream``).
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache

from openai import OpenAI, OpenAIError

from config import settings

logger = logging.getLogger(__name__)


class GrokUnavailable(RuntimeError):
    """The Grok API could not be reached or refused the request.

    Most commonly a 403 ("newly created team doesn't have any credits") while
    waiting on a top-up, but also covers network errors and bad keys. Carries a
    human-readable message the UI can surface verbatim.
    """


@lru_cache
def get_client() -> OpenAI:
    return OpenAI(
        api_key=settings.grok_api_key,
        base_url=settings.grok_base_url,
        timeout=60.0,
        max_retries=1,
    )


def _friendly_error(exc: Exception) -> GrokUnavailable:
    msg = str(exc)
    if "credit" in msg.lower() or "403" in msg or "permission" in msg.lower():
        return GrokUnavailable(
            "The Grok API rejected the request — the xAI team has no credits or "
            "licences yet. Add credits at console.x.ai and retry. (Retrieval and "
            "citations below are live; only the generated answer is unavailable.)"
        )
    return GrokUnavailable(f"Grok API is unavailable: {msg}")


def chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> str:
    """One-shot chat completion → full assistant text.

    Raises ``GrokUnavailable`` on any API/network error.
    """
    client = get_client()
    try:
        resp = client.chat.completions.create(
            model=settings.grok_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens or settings.max_tokens,
        )
    except OpenAIError as exc:
        logger.warning("Grok chat call failed: %s", exc)
        raise _friendly_error(exc) from exc
    return resp.choices[0].message.content or ""


def stream_chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> Iterator[str]:
    """Streaming chat completion → yields text deltas as they arrive.

    Raises ``GrokUnavailable`` if the stream cannot be opened. Errors that occur
    mid-stream are logged and end the generator (partial text already yielded).
    """
    client = get_client()
    try:
        stream = client.chat.completions.create(
            model=settings.grok_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens or settings.max_tokens,
            stream=True,
        )
    except OpenAIError as exc:
        logger.warning("Grok stream open failed: %s", exc)
        raise _friendly_error(exc) from exc

    try:
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            text = getattr(delta, "content", None)
            if text:
                yield text
    except OpenAIError as exc:  # pragma: no cover - mid-stream network drop
        logger.warning("Grok stream interrupted: %s", exc)
        raise _friendly_error(exc) from exc
