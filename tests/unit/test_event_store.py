"""Tests for the durable event sink (SQLite file, zero network)."""

from datetime import UTC, datetime

import pytest

from agentmarket.core.events import EventLog, EventType
from agentmarket.store.db import Database
from agentmarket.store.events import StoredEvent, attach_sink
from agentmarket.store.replay import ReplayError, verify_stream
from agentmarket.store.repos import EventRepository

pytestmark = pytest.mark.asyncio


async def test_sink_persists_every_appended_event(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/e.db")
    await db.init()
    log = EventLog(run_id="r1")
    sink = attach_sink(log, db)

    log.append(datetime.now(UTC), EventType.TASK_POSTED, {"task_id": "t1"})
    log.append(datetime.now(UTC), EventType.BID_SUBMITTED, {"task_id": "t1"})
    async with db.session() as s:
        events = await EventRepository(s).list_run("r1")
    assert [e.event_type for e in events] == ["task_posted", "bid_submitted"]
    assert [e.seq for e in events] == [1, 2]
    assert all(e.checksum for e in events)
    sink.close()
    await db.close()


async def test_sink_survives_reopen(tmp_path):
    url = f"sqlite+aiosqlite:///{tmp_path}/e.db"
    db1 = Database(url)
    await db1.init()
    log = EventLog(run_id="r1")
    sink = attach_sink(log, db1)
    log.append(datetime.now(UTC), EventType.TASK_POSTED, {"task_id": "t1"})
    sink.close()
    await db1.close()  # simulated kill
    db2 = Database(url)  # fresh process
    async with db2.session() as s:
        events = await EventRepository(s).list_run("r1")
    assert len(events) == 1 and events[0].payload["task_id"] == "t1"
    await db2.close()


async def test_tampered_event_detected(tmp_path):
    db = Database(f"sqlite+aiosqlite:///{tmp_path}/e.db")
    await db.init()
    async with db.session() as s:
        s.add(
            StoredEvent(
                run_id="r",
                event_id="tampered-1",
                event_type="x",
                aggregate_id="a",
                actor_id=None,
                ts=datetime(2026, 1, 1, tzinfo=UTC),
                schema_version=1,
                correlation_id="c",
                causation_id=None,
                payload={"k": "v"},
                checksum="bogus",
            )
        )
        await s.commit()
    with pytest.raises(ReplayError):
        await verify_stream(db, "r")
    await db.close()
