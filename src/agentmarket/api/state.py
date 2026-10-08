"""Shared API state: one lifecycle singleton per process."""

from __future__ import annotations

import asyncio

from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.store.db import Database
from agentmarket.store.events import SqlEventSink, attach_sink
from agentmarket.store.replay import rebuild, verify_stream

lifecycle = MarketLifecycle()

_db: Database | None = None
_sink: SqlEventSink | None = None


def reset() -> None:
    """Reset singleton (tests only)."""
    global lifecycle, _db, _sink  # noqa: PLW0603 - singleton reset for tests
    if _sink is not None:
        _sink.close()
        _sink = None
    _db = None
    lifecycle = MarketLifecycle()


def configure_persistence(db_url: str | None) -> str:
    """Attach durable sink (+ rebuild prior state). Returns mode description."""
    global _db, _sink  # noqa: PLW0603 - process singletons
    if not db_url:
        return "memory"
    if _db is not None and _db.url == db_url:
        return "durable"
    _db = Database(db_url)
    asyncio.run(_db.init())
    _sink = attach_sink(lifecycle.log, _db)
    return "durable"


async def rebuild_default() -> int:
    """Rebuild the singleton from the durable 'default' stream. Returns events."""
    global lifecycle, _sink  # noqa: PLW0603 - process singleton
    if _db is None:
        return 0
    try:
        count = await verify_stream(_db, "default")
    except Exception:
        return 0
    rebuilt = await rebuild(_db, "default")
    if _sink is not None:
        _sink.close()
    lifecycle = rebuilt
    if _db is not None:
        _sink = attach_sink(lifecycle.log, _db)
    return count


def db() -> Database | None:
    """Current database handle (None in memory mode)."""
    return _db
