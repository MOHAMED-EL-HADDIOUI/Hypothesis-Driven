"""FastAPI authentication dependencies (Bearer token or X-API-Key)."""

from __future__ import annotations

from fastapi import Depends, Request
from fastapi.responses import JSONResponse

from agentmarket.security.auth import KeyStore, Principal
from agentmarket.security.errors import AppError, AuthenticationError, AuthorizationError
from agentmarket.security.ratelimit import default_limiter


def get_store(request: Request) -> KeyStore | None:
    """Key store attached to the app (None means authentication disabled)."""
    return getattr(request.app.state, "key_store", None)


async def get_principal(request: Request) -> Principal:
    """Authenticate the caller. Anonymous only when no store is configured."""
    store = get_store(request)
    if store is None:
        return Principal(key_id="anonymous-open-mode", roles=frozenset({"admin"}))
    raw = request.headers.get("authorization", "")
    if raw.lower().startswith("bearer "):
        raw = raw[7:]
    else:
        raw = request.headers.get("x-api-key", "") or request.query_params.get("token", "")
    averify = getattr(store, "averify", None)
    principal = await averify(raw) if averify is not None else store.verify(raw)
    if principal is None:
        raise AuthenticationError("invalid or missing API key")
    return principal


def require_roles(*roles: str):  # type: ignore[no-untyped-def]
    """Dependency factory enforcing any-of roles."""

    async def _check(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.has_role(*roles):
            raise AuthorizationError(f"requires one of {roles}")
        return principal

    return _check


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Client-safe error envelope (never stack traces or secrets)."""
    return JSONResponse(
        status_code=exc.status_code, content={"error": exc.code, "detail": str(exc)}
    )


def rate_limited(route: str):  # type: ignore[no-untyped-def]
    """Dependency factory enforcing per-principal rate budget."""

    async def _check(request: Request) -> None:
        store = get_store(request)
        if store is None:
            return  # dev/test open mode: no limiter identity available
        principal = await get_principal(request)
        default_limiter.check(f"{principal.key_id}:{route}")

    return _check
