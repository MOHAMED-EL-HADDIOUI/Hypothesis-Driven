"""Durable event sink: EventLog.subscribe -> one row per event.

Writes run on a dedicated worker thread with its own event loop, so appends
are durable before subscribe() returns — deterministic in tests and safe
inside async route handlers. Tamper evidence: sha256 over the canonical JSON
payload, verified on replay.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import queue
import threading
import uuid
from datetime import datetime
from typing import Any

from agentmarket.core.events import Event, EventLog
from agentmarket.store.db import Database
from agentmarket.store.models import StoredEvent


def checksum_of(payload: dict[str, Any]) -> str:
    """Canonical sha256 of an event payload."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def _payload_json(payload: dict[str, Any]) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(json.dumps(payload, default=str))
    return data


def event_to_row(event: Event) -> StoredEvent:
    """Convert a domain event to its durable row (shared by sink + bulk load)."""
    payload = _payload_json(event.payload)
    ts = event.ts if isinstance(event.ts, datetime) else datetime.fromisoformat(str(event.ts))
    return StoredEvent(
        event_id=str(uuid.uuid4()),
        run_id=event.run_id,
        event_type=event.type.value,
        aggregate_id=str(event.payload.get("task_id", event.payload.get("agent_id", ""))),
        actor_id=event.payload.get("agent_id"),
        ts=ts,
        schema_version=1,
        correlation_id=f"{event.run_id}:{event.seq}",
        causation_id=None,
        payload=payload,
        checksum=checksum_of(payload),
    )


class SqlEventSink:
    """Blocking, ordered, durable event sink."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._queue: queue.Queue[tuple[Event, threading.Event] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:  # shutdown sentinel
                self._queue.task_done()
                return
            event, done = item
            try:
                asyncio.run(self._write(event))
            finally:
                done.set()
                self._queue.task_done()

    async def _write(self, event: Event) -> None:
        async with self._db.session() as session:
            session.add(event_to_row(event))

    def save(self, event: Event) -> None:
        """Persist one event; returns after commit (or raises)."""
        done = threading.Event()
        self._queue.put((event, done))
        done.wait()

    def close(self) -> None:
        """Flush and stop the worker thread."""
        self._queue.put(None)
        self._thread.join(timeout=30)


def attach_sink(log: EventLog, db: Database) -> SqlEventSink:
    """Subscribe a durable sink; returns it for lifecycle management."""
    sink = SqlEventSink(db)
    log.subscribe(sink.save)
    return sink
