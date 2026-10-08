"""Async database engine/session factory (Postgres prod, SQLite tests/dev)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from agentmarket.store.models import Base


class Database:
    """Engine owner. One instance per process (or per test file)."""

    def __init__(self, url: str) -> None:
        self.url = url
        kwargs: dict[str, Any] = {"future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        self._engine = create_async_engine(url, **kwargs)
        self._sessions = async_sessionmaker(self._engine, class_=AsyncSession,
                                            expire_on_commit=False)

    async def init(self) -> None:
        """Create tables (dev/test). Production uses alembic migrations."""
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Transactional scope: commits on success, rolls back on error."""
        async with self._sessions() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def close(self) -> None:
        """Release all connections (simulates process death for tests)."""
        await self._engine.dispose()
