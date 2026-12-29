"""Celery application — broker/backend on Redis. Worker service entrypoint."""
from __future__ import annotations

import logging

from celery import Celery
from celery.signals import worker_process_init

from config import settings

logger = logging.getLogger(__name__)

celery = Celery(
    "epc_ai",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["tasks"],
)

celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    timezone="UTC",
    broker_connection_retry_on_startup=True,
)


@worker_process_init.connect
def _warm_embedding_model(**_kwargs) -> None:
    """Load the sentence-transformer once per worker process at startup, so the
    first ingest task does not pay the model-load cost (spec section 4.1)."""
    from services.embeddings import get_model

    logger.info("Warming embedding model at worker startup ...")
    get_model()
    logger.info("Embedding model ready.")


@celery.task(name="ping")
def ping() -> str:
    """Trivial task to verify the worker is alive."""
    return "pong"
