"""Repository interfaces (domain never touches SQL directly)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import select

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

from agentmarket.store.models import (
    AwardRow,
    BidRow,
    CostEntryRow,
    ReputationRow,
    RunRow,
    StoredEvent,
    TaskRow,
)


class EventRepository:
    """Append-only event access."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def list_run(self, run_id: str) -> list[StoredEvent]:
        """Ordered stream for one run."""
        rows = await self._s.execute(
            select(StoredEvent).where(StoredEvent.run_id == run_id).order_by(StoredEvent.seq)
        )
        return list(rows.scalars().all())


class MarketRepository:
    """Tasks, bids, awards."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def save_task(self, row: TaskRow) -> None:
        await self._s.merge(row)

    async def get_task(self, task_id: str) -> TaskRow | None:
        return await self._s.get(TaskRow, task_id)

    async def save_bid(self, row: BidRow) -> None:
        await self._s.merge(row)

    async def save_award(self, row: AwardRow) -> None:
        await self._s.merge(row)


class ReputationRepository:
    """Beta posterior snapshots (audit trail via events + reason)."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def save(self, row: ReputationRow) -> None:
        await self._s.merge(row)

    async def get(self, agent_id: str, skill: str) -> ReputationRow | None:
        return await self._s.get(ReputationRow, {"agent_id": agent_id, "skill": skill})


class CostRepository:
    """Booked spend entries (idempotent by idem_key)."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def add(self, row: CostEntryRow) -> None:
        self._s.add(row)


class ExperimentRepository:
    """Run manifests (immutable once written)."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def save(self, row: RunRow) -> None:
        await self._s.merge(row)

    async def get(self, run_id: str) -> RunRow | None:
        return await self._s.get(RunRow, run_id)
