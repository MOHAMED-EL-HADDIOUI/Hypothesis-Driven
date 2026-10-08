"""FastAPI application entry point (spec §7, §8).

Run with::

    uvicorn agentmarket.api.main:app
    # or
    python -m agentmarket.api.main
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn

from agentmarket.api import state
from agentmarket.api.routes import create_app
from agentmarket.security.auth import KeyStore
from agentmarket.security.dbkeys import DbKeyStore
from agentmarket.store.db import Database

_key_store = KeyStore()
_db_key_store: DbKeyStore | None = None


@asynccontextmanager
async def lifespan(app: object) -> AsyncIterator[None]:
    """Startup: attach durable sink + rebuild prior state when configured."""
    del app
    from agentmarket.experiments.http import ClientManager

    manager = ClientManager()
    await manager.client()  # warm the shared pool
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        state.configure_persistence(db_url)
        await state.rebuild_default()
    try:
        yield
    finally:
        await manager.aclose()  # no leaked sockets or sessions
        if state.db() is not None:
            await state.db().close()  # type: ignore[union-attr]


app = create_app(lifespan=lifespan)


def build_app() -> object:
    """Production app: authentication enforced whenever keys exist.

    With a database configured, keys live in the api_keys table (survive
    restarts); otherwise the process-local memory store is used. With an
    empty store every request is rejected until an operator provisions keys.
    Set AGENTMARKET_ALLOW_ANONYMOUS=1 only for throwaway local development.
    """
    if os.environ.get("AGENTMARKET_ALLOW_ANONYMOUS") == "1":
        return create_app(lifespan=lifespan)
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        global _db_key_store  # noqa: PLW0603 - process singleton
        if _db_key_store is None:
            db = Database(db_url)
            asyncio.run(db.init())
            _db_key_store = DbKeyStore(db)
        return create_app(lifespan=lifespan, auth_store=_db_key_store)
    return create_app(lifespan=lifespan, auth_store=_key_store)


def main() -> None:
    """Run the API with uvicorn (development entry point)."""
    host = os.environ.get("AGENTMARKET_HOST", "0.0.0.0")
    port = int(os.environ.get("AGENTMARKET_PORT", "8000"))
    uvicorn.run("agentmarket.api.main:build_app", host=host, port=port,
                reload=False, factory=True)


if __name__ == "__main__":
    main()
