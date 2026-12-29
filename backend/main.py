"""
FastAPI application entrypoint for the EPC-AI Project Intelligence Platform.

Phase 1 scope: health check, CORS, DB wiring. Later phases mount the
document / chat / compliance / dashboard routers under /api.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.auth import require_auth, router as auth_router
from api.routes import MAX_UPLOAD_BYTES, router as api_router
from config import settings


class _UploadTooLarge(Exception):
    pass


class UploadBodyLimitMiddleware:
    def __init__(self, app, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/api/documents/upload"
        ):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        content_length = headers.get(b"content-length")
        if content_length:
            try:
                if int(content_length) > self.max_bytes:
                    await self._respond_too_large(send)
                    return
            except ValueError:
                pass

        total_bytes = 0

        async def limited_receive():
            nonlocal total_bytes
            message = await receive()
            if message["type"] == "http.request":
                total_bytes += len(message.get("body", b""))
                if total_bytes > self.max_bytes:
                    raise _UploadTooLarge
            return message

        response_started = False

        async def tracked_send(message):
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _UploadTooLarge:
            if response_started:
                raise
            await self._respond_too_large(send)

    async def _respond_too_large(self, send) -> None:
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send(
            {
                "type": "http.response.body",
                "body": b'{"detail":"request exceeds the upload size limit"}',
            }
        )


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
    UploadBodyLimitMiddleware,
    max_bytes=MAX_UPLOAD_BYTES + 128 * 1024,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/api")
app.include_router(api_router, prefix="/api", dependencies=[Depends(require_auth)])


@app.get("/api/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "epc-ai"}


@app.get("/")
async def root() -> dict[str, str]:
    return {"service": "epc-ai", "docs": "/docs", "health": "/api/health"}
