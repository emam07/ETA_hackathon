"""
LLM client — provider-agnostic, OpenAI-compatible (spec section 3.2).

Any OpenAI-compatible chat API works here by changing three env vars:
  * LLM_API_KEY / LLM_BASE_URL / LLM_MODEL
Default: NVIDIA AI Foundry free tier with `mistralai/mistral-small-4-119b-2603`
(fast, returns clean JSON). Legacy `GROK_API_KEY` / `GROK_BASE_URL` /
`GROK_MODEL` are still honoured if `LLM_API_KEY` is unset (see config.py).

This module provides:
  * ``get_client()``     — cached OpenAI client pointed at the chosen base URL.
  * ``chat()``           — one-shot completion, returns the full text.
  * ``stream_chat()``    — generator yielding text deltas for SSE streaming.
  * ``GrokUnavailable``  — raised when the API is unreachable / unauthorised
                            or out of credits. The agents catch this so the
                            RAG copilot still returns citations and the
                            dashboard falls back to a deterministic briefing
                            instead of 500-ing.

The class is still named ``GrokUnavailable`` for backward compat with the three
agents and the route that catch it; think of it as "LLMUnavailable".

Both call helpers are synchronous (the openai SDK's blocking client). The RAG
path calls them from a worker thread so the FastAPI event loop never blocks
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
    """The LLM API could not be reached or refused the request.

    Most commonly a 403 ("team doesn't have any credits") on a free tier, but
    also covers network errors and bad keys. Carries a human-readable message
    the UI can surface verbatim.
    """


@lru_cache
def get_client() -> OpenAI:
    return OpenAI(
        api_key=settings.effective_llm_api_key or "missing",
        base_url=settings.effective_llm_base_url,
        timeout=120.0,
        max_retries=0,
    )


def _friendly_error(exc: Exception) -> GrokUnavailable:
    msg = str(exc)
    low = msg.lower()
    if "credit" in low or "403" in msg or "permission" in low or "quota" in low:
        return GrokUnavailable(
            "The LLM provider rejected the request — the API team has no credits "
            "or licences yet. Add credits at the provider console and retry, or "
            "point LLM_API_KEY/LLM_BASE_URL/LLM_MODEL at another OpenAI-compatible "
            "endpoint. (Retrieval and citations below are live; only the generated "
            "answer is unavailable.)"
        )
    return GrokUnavailable(f"The LLM API is unavailable: {msg}")


def chat(
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
    timeout: float | None = None,
) -> str:
    """One-shot chat completion → full assistant text.

    Raises ``GrokUnavailable`` on any API/network error. ``timeout`` lets a
    caller with a large prompt (e.g. compliance) wait longer than the default.
    """
    client = get_client()
    try:
        resp = client.with_options(timeout=timeout) if timeout else client
        resp = resp.chat.completions.create(
            model=settings.effective_llm_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens or settings.max_tokens,
        )
    except OpenAIError as exc:
        logger.warning("LLM chat call failed: %s", exc)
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
            model=settings.effective_llm_model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens or settings.max_tokens,
            stream=True,
        )
    except OpenAIError as exc:
        logger.warning("LLM stream open failed: %s", exc)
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
        logger.warning("LLM stream interrupted: %s", exc)
        raise _friendly_error(exc) from exc
