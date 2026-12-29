"""Shared-secret browser session authentication for the single-user demo."""
from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr

from config import settings

router = APIRouter()

COOKIE_NAME = "epc_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_WINDOW_SECONDS = 60
MAX_FAILED_LOGINS = 5
MAX_TRACKED_CLIENTS = 10_000
_failed_logins: dict[str, deque[float]] = defaultdict(deque)


class LoginRequest(BaseModel):
    secret: SecretStr


def _configured_secret() -> str:
    secret = settings.api_auth_secret
    if len(secret) < 32:
        raise HTTPException(
            status_code=503,
            detail="API_AUTH_SECRET must be configured with at least 32 characters",
        )
    return secret


def _session_cookie(secret: str, now: int) -> str:
    expires = now + SESSION_TTL_SECONDS
    payload = f"{now}.{expires}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _valid_session(cookie: str | None, secret: str, now: int) -> bool:
    if not cookie:
        return False
    try:
        issued_text, expires_text, supplied_signature = cookie.split(".", 2)
        issued, expires = int(issued_text), int(expires_text)
    except (ValueError, TypeError):
        return False

    if issued > now or expires <= now or expires - issued != SESSION_TTL_SECONDS:
        return False

    payload = f"{issued}.{expires}"
    expected = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(supplied_signature, expected)


def require_auth(request: Request) -> None:
    secret = _configured_secret()
    if not _valid_session(request.cookies.get(COOKIE_NAME), secret, int(time.time())):
        raise HTTPException(status_code=401, detail="authentication required")
    origin = request.headers.get("origin")
    if (
        request.method in {"POST", "PUT", "PATCH", "DELETE"}
        and origin
        and origin not in settings.cors_origins
    ):
        raise HTTPException(status_code=403, detail="request origin is not allowed")


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_login_rate(client_key: str, now: float) -> deque[float]:
    for key, history in list(_failed_logins.items()):
        while history and now - history[0] >= LOGIN_WINDOW_SECONDS:
            history.popleft()
        if not history:
            _failed_logins.pop(key, None)
    if client_key not in _failed_logins and len(_failed_logins) >= MAX_TRACKED_CLIENTS:
        _failed_logins.pop(next(iter(_failed_logins)))

    attempts = _failed_logins[client_key]
    if len(attempts) >= MAX_FAILED_LOGINS:
        raise HTTPException(status_code=429, detail="too many failed login attempts")
    return attempts


@router.get("/auth/session")
async def session(request: Request) -> dict[str, bool]:
    secret = _configured_secret()
    return {
        "authenticated": _valid_session(
            request.cookies.get(COOKIE_NAME), secret, int(time.time())
        )
    }


@router.post("/auth/login")
async def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, bool]:
    configured_secret = _configured_secret()
    client_key = _client_key(request)
    attempts = _check_login_rate(client_key, time.monotonic())
    supplied_secret = payload.secret.get_secret_value()

    if not hmac.compare_digest(supplied_secret, configured_secret):
        attempts.append(time.monotonic())
        raise HTTPException(status_code=401, detail="invalid credentials")

    _failed_logins.pop(client_key, None)
    response.set_cookie(
        key=COOKIE_NAME,
        value=_session_cookie(configured_secret, int(time.time())),
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=settings.api_auth_cookie_secure,
        samesite="strict",
        path="/api",
    )
    return {"authenticated": True}


@router.post("/auth/logout")
async def logout(response: Response) -> dict[str, bool]:
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/api",
        httponly=True,
        secure=settings.api_auth_cookie_secure,
        samesite="strict",
    )
    return {"authenticated": False}
