"""
Celery tasks for async document ingestion (spec section 4.1).

ingest_document(document_id):
  1. Parse the file (PDF / DOCX / XLSX) preserving page/row context.
  2. Chunk (500 tokens, 100 overlap, sentence-preserving, cl100k_base).
  3. Embed all chunks of the document in one batch (all-MiniLM-L6-v2).
  4. Insert chunk_text + embedding + page_num + metadata into pgvector.
  5. Update the document status: indexing -> ready (or error on failure).

Runs in the (sync) Celery worker process, so it uses the sync DB session.
"""
from __future__ import annotations

import logging

from celery_app import celery
from database import SyncSessionLocal
from models import Chunk, Document
from services.embeddings import embed_texts
from services.ingestion import build_chunk_records

logger = logging.getLogger(__name__)


@celery.task(name="ingest_document", bind=True)
def ingest_document(self, document_id: str) -> dict:
    """Parse -> chunk -> embed -> store. Returns a small status summary."""
    with SyncSessionLocal() as db:
        document = db.get(Document, document_id)
        if document is None:
            logger.error("ingest_document: document %s not found", document_id)
            return {"document_id": document_id, "status": "error",
                    "error": "document not found"}

        document.ingestion_status = "indexing"
        db.commit()

        try:
            # Re-ingest safe: clear any prior chunks for this document.
            db.query(Chunk).filter(Chunk.document_id == document.id).delete()
            db.commit()

            records = build_chunk_records(
                document.file_path,
                document_id=str(document.id),
                filename=document.filename,
                doc_type=document.doc_type,
            )

            if not records:
                document.ingestion_status = "ready"
                db.commit()
                logger.warning("ingest_document: %s produced 0 chunks",
                               document.filename)
                return {"document_id": document_id, "status": "ready",
                        "chunk_count": 0}

            # Batch-embed every chunk of this document together.
            embeddings = embed_texts([r["text"] for r in records])

            for rec, vector in zip(records, embeddings):
                db.add(
                    Chunk(
                        document_id=document.id,
                        chunk_text=rec["text"],
                        embedding=vector,
                        page_num=rec["page_num"],
                        doc_metadata=rec["metadata"],
                    )
                )

            document.ingestion_status = "ready"
            db.commit()

            chunk_count = len(records)
            logger.info("ingest_document: %s -> %d chunks indexed",
                        document.filename, chunk_count)
            return {"document_id": document_id, "status": "ready",
                    "chunk_count": chunk_count}

        except Exception as exc:  # noqa: BLE001 — surface + persist error state
            db.rollback()
            document = db.get(Document, document_id)
            if document is not None:
                document.ingestion_status = "error"
                db.commit()
            logger.exception("ingest_document failed for %s", document_id)
            return {"document_id": document_id, "status": "error", "error": str(exc)}
