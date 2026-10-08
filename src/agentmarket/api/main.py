"""FastAPI application entry point (spec §7, §8).

Run with::

    uvicorn agentmarket.api.main:app
    # or
    python -m agentmarket.api.main
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn

from agentmarket.api import state
from agentmarket.api.routes import create_app


@asynccontextmanager
async def lifespan(app: object) -> AsyncIterator[None]:
    """Startup: attach durable sink + rebuild prior state when configured."""
    del app
    db_url = os.environ.get("DATABASE_URL")
    if db_url:
        state.configure_persistence(db_url)
        await state.rebuild_default()
    yield


app = create_app(lifespan=lifespan)


def main() -> None:
    """Run the API with uvicorn (development entry point)."""
    host = os.environ.get("AGENTMARKET_HOST", "0.0.0.0")
    port = int(os.environ.get("AGENTMARKET_PORT", "8000"))
    uvicorn.run("agentmarket.api.main:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
