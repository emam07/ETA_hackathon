"""
Manual retrieval sanity check for the ingestion pipeline (spec section 15).

Connects to pgvector directly, embeds a set of queries with the same
all-MiniLM-L6-v2 model used at ingest time, runs a top-k cosine similarity
search, and prints the retrieved chunks with page number + similarity score.

Run inside the backend container (after scripts/seed_demo.py):
    docker compose exec backend python scripts/test_ingestion.py

Acceptance (checked automatically for the first query):
    "What is the required UPS backup duration?" must return a chunk from
    DC-SPEC-UPS-001 about "10 minutes at full load" in the top 3, similarity > 0.6.
"""
from __future__ import annotations

import os
import sys

# Ensure the app root (/app) is importable when run as `python scripts/test_ingestion.py`
# — Python only puts the script's own dir (/app/scripts) on sys.path by default.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database import sync_engine
from services.embeddings import embed_query
from services.vector_store import similarity_search_sync

TOP_K = 5

QUERIES = [
    "What is the required UPS backup duration?",
    "What is the UPS rated capacity in kVA?",
    "What RFIs are open for UPS installation?",
    "Which activities are delayed in the schedule?",
]


def _print_results(query: str, results: list[dict]) -> None:
    print("=" * 88)
    print(f"QUERY: {query}")
    print("-" * 88)
    if not results:
        print("  (no chunks returned — is the DB seeded?)")
        return
    for rank, r in enumerate(results, start=1):
        page = r["page_num"]
        page_str = f"p.{page}" if page is not None else "—"
        text = " ".join(r["chunk_text"].split())
        snippet = text[:240] + ("…" if len(text) > 240 else "")
        print(f"  #{rank}  sim={r['similarity']:.3f}  [{r['filename']} {page_str}]")
        print(f"       {snippet}")
    print()


def _check_acceptance(results: list[dict]) -> bool:
    """First query: DC-SPEC-UPS-001 '10 minutes' chunk in top 3, sim > 0.6."""
    for r in results[:3]:
        text = r["chunk_text"].lower()
        if (
            "dc-spec-ups-001" in r["filename"].lower()
            and "10 min" in text
            and r["similarity"] > 0.6
        ):
            return True
    return False


def main() -> int:
    with sync_engine.connect() as conn:
        first_results: list[dict] | None = None
        for query in QUERIES:
            vector = embed_query(query)
            results = similarity_search_sync(conn, vector, top_k=TOP_K)
            _print_results(query, results)
            if first_results is None:
                first_results = results

    print("=" * 88)
    passed = _check_acceptance(first_results or [])
    if passed:
        print("ACCEPTANCE PASSED: UPS '10 minutes at full load' chunk found in top 3 "
              "with similarity > 0.6.")
        return 0
    print("ACCEPTANCE CHECK: expected UPS '10 minutes' chunk (DC-SPEC-UPS-001) in "
          "the top 3 with similarity > 0.6 — NOT satisfied. Review results above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
