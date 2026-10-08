"""Replay: verify stream integrity + rebuild derived state deterministically.

Invariant: durable event history + deterministic domain functions
=> reproducible derived state.
"""

from __future__ import annotations

from agentmarket.store.db import Database
from agentmarket.store.events import checksum_of
from agentmarket.store.repos import EventRepository


class ReplayError(Exception):
    """Corrupt, gapped, or tampered event stream."""


async def verify_stream(db: Database, run_id: str) -> int:
    """Verify per-run ordering and checksums. Returns event count."""
    async with db.session() as session:
        events = await EventRepository(session).list_run(run_id)
    if not events:
        raise ReplayError(f"empty stream for run {run_id}")
    seqs = [e.seq for e in events]
    if seqs != sorted(seqs):
        raise ReplayError(f"stream out of order for run {run_id}")
    for event in events:
        if event.checksum != checksum_of(event.payload):
            raise ReplayError(f"checksum mismatch at event {event.event_id}")
    return len(events)
