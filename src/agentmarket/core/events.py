"""Event log system for append-only, replayable events."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

import polars as pl


class EventType(StrEnum):
    """Event types for the event log."""

    # Task lifecycle
    TASK_POSTED = "task_posted"
    AUCTION_OPENED = "auction_opened"
    BID_SUBMITTED = "bid_submitted"
    AUCTION_CLEARED = "auction_cleared"
    TASK_AWARDED = "task_awarded"
    TASK_STARTED = "task_started"
    RESULT_SUBMITTED = "result_submitted"
    EVALUATION_DONE = "evaluation_done"
    PAYMENT_SETTLED = "payment_settled"
    STAKE_SLASHED = "stake_slashed"
    STAKE_RETURNED = "stake_returned"
    CAP_APPLIED = "cap_applied"
    TASK_REPOSTED = "task_reposted"
    TASK_EXPIRED = "task_expired"
    TASK_FAILED = "task_failed"

    # Market events
    PRICE_UPDATED = "price_updated"
    REPUTATION_UPDATED = "reputation_updated"

    # Ledger events
    ESCROW_LOCKED = "escrow_locked"
    STAKE_LOCKED = "stake_locked"
    PAYMENT_MADE = "payment_made"
    REFUND_ISSUED = "refund_issued"
    GRANT_ISSUED = "grant_issued"
    DEMURRAGE_APPLIED = "demurrage_applied"

    # Agent events
    AGENT_REGISTERED = "agent_registered"
    AGENT_FROZEN = "agent_frozen"

    # Risk events
    RISK_FLAG_RAISED = "risk_flag_raised"

    # Provider call events (every attempt lands here; see live_run retry loop)
    LLM_CALL = "llm_call"


@dataclass(frozen=True)
class Event:
    """An event in the append-only log.

    Invariants:
        - seq is monotonically increasing
        - ts is non-decreasing
    """

    seq: int
    run_id: str
    ts: datetime
    type: EventType
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "seq": self.seq,
            "run_id": self.run_id,
            "ts": self.ts.isoformat(),
            "type": self.type.value,
            "payload": serialize_payload(self.payload),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Event:
        """Deserialize from dictionary."""
        return cls(
            seq=data["seq"],
            run_id=data["run_id"],
            ts=datetime.fromisoformat(data["ts"]),
            type=EventType(data["type"]),
            payload=deserialize_payload(data["payload"]),
        )


def serialize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Serialize payload values for JSON storage."""
    result: dict[str, Any] = {}
    for key, value in payload.items():
        if isinstance(value, Decimal):
            result[key] = {"__type__": "Decimal", "value": str(value)}
        elif isinstance(value, datetime):
            result[key] = {"__type__": "datetime", "value": value.isoformat()}
        elif isinstance(value, dict):
            result[key] = serialize_payload(value)
        elif isinstance(value, list):
            result[key] = [serialize_item(item) for item in value]
        else:
            result[key] = value
    return result


def serialize_item(item: Any) -> Any:
    """Serialize a single item."""
    if isinstance(item, Decimal):
        return {"__type__": "Decimal", "value": str(item)}
    elif isinstance(item, datetime):
        return {"__type__": "datetime", "value": item.isoformat()}
    elif isinstance(item, dict):
        return serialize_payload(item)
    elif isinstance(item, list):
        return [serialize_item(i) for i in item]
    return item


def deserialize_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Deserialize payload values from JSON storage."""

    result = {}
    for key, value in payload.items():
        result[key] = deserialize_item(value)
    return result


def deserialize_item(item: Any) -> Any:
    """Deserialize a single item."""
    if isinstance(item, dict):
        if "__type__" in item:
            if item["__type__"] == "Decimal":
                return Decimal(item["value"])
            elif item["__type__"] == "datetime":
                return datetime.fromisoformat(item["value"])
        return deserialize_payload(item)
    elif isinstance(item, list):
        return [deserialize_item(i) for i in item]
    return item


class EventLog:
    """Append-only event log.

    Thread-safe (for asyncio) append-only log.
    Supports deterministic replay.
    """

    def __init__(self, run_id: str) -> None:
        self.run_id = run_id
        self._events: list[Event] = []
        self._seq = 0
        self._subscribers: list[Callable[[Event], None]] = []

    def append(self, ts: datetime, event_type: EventType, payload: dict[str, Any]) -> Event:
        """Append a new event to the log."""
        self._seq += 1
        event = Event(
            seq=self._seq,
            run_id=self.run_id,
            ts=ts,
            type=event_type,
            payload=payload,
        )
        self._events.append(event)
        # Notify subscribers (never let a subscriber error break the log).
        for callback in self._subscribers:
            with suppress(Exception):
                callback(event)
        return event

    def get_events(
        self, since_seq: int = 0, event_types: list[EventType] | None = None
    ) -> list[Event]:
        """Get events from the log, optionally filtered."""
        events = [e for e in self._events if e.seq > since_seq]
        if event_types:
            events = [e for e in events if e.type in event_types]
        return events

    def replay(self) -> list[Event]:
        """Get all events for deterministic replay."""
        return list(self._events)

    def subscribe(self, callback: Callable[[Event], None]) -> None:
        """Subscribe to new events."""
        self._subscribers.append(callback)

    def __len__(self) -> int:
        return len(self._events)

    def to_parquet(self, path: str) -> None:
        """Export events to Parquet for analysis."""
        rows = []
        for e in self._events:
            row = {
                "seq": e.seq,
                "run_id": e.run_id,
                "ts": e.ts,
                "type": e.type.value,
            }
            # Flatten payload
            for k, v in e.payload.items():
                if isinstance(v, (str, int, float, bool)):
                    row[f"payload.{k}"] = v
            rows.append(row)

        df = pl.DataFrame(rows)
        df.write_parquet(path)


def create_task_posted_event(
    log: EventLog,
    ts: datetime,
    task_id: str,
    skill: str,
    budget: Decimal,
    q_min: float,
    poster_id: str,
) -> Event:
    """Create task posted event."""
    return log.append(
        ts,
        EventType.TASK_POSTED,
        {
            "task_id": task_id,
            "skill": skill,
            "budget": budget,
            "q_min": q_min,
            "poster_id": poster_id,
        },
    )


def create_auction_cleared_event(
    log: EventLog,
    ts: datetime,
    task_id: str,
    winner_id: str | None,
    pay: Decimal | None,
    bids: list[dict[str, Any]],
) -> Event:
    """Create auction cleared event."""
    return log.append(
        ts,
        EventType.AUCTION_CLEARED,
        {
            "task_id": task_id,
            "winner_id": winner_id,
            "pay": pay,
            "bids": bids,
        },
    )


def create_payment_settled_event(
    log: EventLog,
    ts: datetime,
    task_id: str,
    agent_id: str,
    pay: Decimal,
    score: float,
) -> Event:
    """Create payment settled event."""
    return log.append(
        ts,
        EventType.PAYMENT_SETTLED,
        {
            "task_id": task_id,
            "agent_id": agent_id,
            "pay": pay,
            "score": score,
        },
    )
