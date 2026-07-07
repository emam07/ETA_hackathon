"""
FastAPI application entrypoint for the EPC-AI Project Intelligence Platform.

Phase 1 scope: health check, CORS, DB wiring. Later phases mount the
document / chat / compliance / dashboard routers under /api.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routes import router as api_router
from config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm the local embedding model so the first RAG query does not pay the
    # multi-second load cost mid-request. Runs in a thread to avoid blocking
    # startup; failures are non-fatal (embedding will lazy-load on first use).
    import asyncio

    async def _warm() -> None:
        try:
            from services.embeddings import get_model

            await asyncio.get_running_loop().run_in_executor(None, get_model)
        except Exception:  # noqa: BLE001 - warmup is best-effort
            pass

    asyncio.create_task(_warm())
    yield


app = FastAPI(
    title="EPC-AI Project Intelligence Platform",
    version="1.0.0",
    description="RAG copilot + spec-compliance agent for data centre EPC projects.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "epc-ai"}


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "epc-ai", "docs": "/docs", "health": "/api/health"}
