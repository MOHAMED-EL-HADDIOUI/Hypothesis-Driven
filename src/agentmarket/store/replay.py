"""Replay: verify stream integrity + rebuild derived state deterministically.

Invariant: durable event history + deterministic domain functions
=> reproducible derived state.

Rebuild folds recorded EFFECTS (never recomputes the auction): the same
transfer calls with the same arguments and idempotency keys, so replay is
idempotent and order-faithful.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from agentmarket.core.events import EventLog, EventType
from agentmarket.core.models import Award, Bid, CapabilityCard, Task, TaskState
from agentmarket.market.lifecycle import MarketLifecycle
from agentmarket.store.db import Database
from agentmarket.store.events import checksum_of, event_to_row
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


async def persist_log(db: Database, log: EventLog) -> int:
    """Bulk-persist every event in an in-memory log (backfill path)."""
    count = 0
    async with db.session() as session:
        for event in log.replay():
            session.add(event_to_row(event))
            count += 1
    return count


def to_decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def _ts(value: Any) -> datetime:
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


async def rebuild(db: Database, run_id: str) -> MarketLifecycle:
    """Reconstruct a MarketLifecycle by folding the stored event stream."""
    await verify_stream(db, run_id)
    async with db.session() as session:
        events = await EventRepository(session).list_run(run_id)
    lc = MarketLifecycle(run_id=run_id)
    for stored in events:
        p = stored.payload
        t = _ts(stored.ts)
        typ = stored.event_type
        tag = stored.event_id  # unique per stored row: idempotent replay keys
        if typ == "grant_issued":
            lc.ledger = lc.ledger.grant(
                str(p["account"]), to_decimal(p["amount"]), t, idem_key=f"replay-grant-{tag}"
            )
        elif typ == "task_posted":
            task = Task(
                id=str(p["task_id"]),
                skill=str(p.get("skill", "")),
                budget=to_decimal(p.get("budget", "0")),
                q_min=float(p.get("q_min", 0.7)),
                poster_id=str(p.get("poster_id", "")),
            )
            task.state = TaskState.POSTED
            lc.tasks[task.id] = task
            lc.bids[task.id] = []
        elif typ == "escrow_locked":
            if "bump" in p:
                lc.ledger = lc.ledger.transfer(
                    str(p["poster_id"]),
                    f"escrow:{p['task_id']}",
                    to_decimal(p["amount"]),
                    "escrow_lock",
                    t,
                    ref_task=str(p["task_id"]),
                    idem_key=f"escrow_bump_{p['task_id']}_{p['bump']}",
                )
                lc.tasks[str(p["task_id"])].budget += to_decimal(p["amount"])
            else:
                lc.ledger = lc.ledger.create_escrow(
                    str(p["task_id"]), str(p["poster_id"]), to_decimal(p["amount"]), t
                )
        elif typ == "auction_opened":
            lc.tasks[str(p["task_id"])].state = TaskState.AUCTION_OPEN
        elif typ == "bid_submitted":
            lc.bids.setdefault(str(p["task_id"]), []).append(
                Bid(
                    task_id=str(p["task_id"]),
                    agent_id=str(p.get("agent_id", "")),
                    price=to_decimal(p.get("price", "0")),
                    eta_s=float(p.get("eta_s", 60.0)),
                )
            )
        elif typ == "auction_cleared":
            pass  # informational; award event carries the effects
        elif typ == "task_awarded":
            award = Award(
                task_id=str(p["task_id"]),
                agent_id=str(p["agent_id"]),
                pay=to_decimal(p["pay"]),
                stake=to_decimal(p["stake"]),
            )
            lc.ledger = lc.ledger.stake(award.task_id, award.agent_id, award.stake, t)
            lc.awards[award.task_id] = award
            lc.tasks[award.task_id].state = TaskState.EXECUTING
        elif typ == "stake_locked":
            pass  # folded with task_awarded
        elif typ == "result_submitted":
            lc.results[str(p["task_id"])] = p.get("result", {})
            lc.tasks[str(p["task_id"])].state = TaskState.SUBMITTED
        elif typ == "evaluation_done":
            task = lc.tasks[str(p["task_id"])]
            task.state = TaskState.EVALUATING
            lc.reputation.update(
                str(p.get("agent_id", "")), task.skill, float(p.get("score", 0.0)), t
            )
        elif typ == "stake_returned":
            lc.ledger = lc.ledger.return_stake(str(p["task_id"]), str(p["agent_id"]), t)
        elif typ == "payment_settled":
            task = lc.tasks[str(p["task_id"])]
            lc.ledger = lc.ledger.release_escrow(
                str(p["task_id"]),
                str(p["agent_id"]),
                to_decimal(p["pay"]),
                to_decimal(p.get("refund", "0")),
                t,
                poster_id=task.poster_id,
            )
            task.state = TaskState.SETTLED
        elif typ == "stake_slashed":
            lc.ledger = lc.ledger.slash_stake(str(p["task_id"]), t)
            lc.tasks[str(p["task_id"])].state = TaskState.FAILED
        elif typ == "task_failed":
            lc.tasks[str(p["task_id"])].state = TaskState.FAILED
        elif typ == "task_reposted":
            task = lc.tasks[str(p["task_id"])]
            task.budget = to_decimal(p["budget"])
            task.state = TaskState.POSTED
            lc.bids[task.id] = []
        elif typ == "task_expired":
            lc.tasks[str(p["task_id"])].state = TaskState.EXPIRED
        elif typ == "agent_registered":
            skills = {k: float(v) for k, v in (p.get("skills", {}) or {}).items()}
            card = CapabilityCard(skills=skills, tier=str(p.get("tier", "small")))
            for skill in skills:
                rep = lc.reputation.engine.initialize_from_card(str(p["agent_id"]), skill, card, t)
                lc.reputation._reps[(str(p["agent_id"]), skill)] = rep
            lc.agent_status[str(p["agent_id"])] = "active"
        elif typ == "agent_frozen":
            lc.agent_status[str(p["agent_id"])] = "frozen"
        elif typ == "demurrage_applied":
            lc.ledger = lc.ledger.transfer(
                str(p["agent_id"]),
                "treasury",
                to_decimal(p["amount"]),
                "demurrage",
                t,
                idem_key=f"replay-demurrage-{tag}",
            )
        elif typ == "cap_applied":
            lc.ledger = lc.ledger.transfer(
                str(p["agent_id"]),
                "treasury",
                to_decimal(p["amount"]),
                "cap",
                t,
                idem_key=f"replay-cap-{tag}",
            )
        # informational only: price_updated, reputation_updated, risk_flag_raised,
        # llm_call, task_started, refund_issued, payment_made, repost internals
    # Hand the rebuilt state a replayable log (dashboard + audit consumers).
    fresh = EventLog(run_id=run_id)
    for stored in events:
        fresh.append(_ts(stored.ts), EventType(stored.event_type), stored.payload)
    lc.log = fresh
    return lc


def verify_consistency(a: MarketLifecycle, b: MarketLifecycle) -> list[str]:
    """Compare two lifecycles; empty list means identical derived state."""
    diffs: list[str] = []
    if {t: t2.state.value for t, t2 in a.tasks.items()} != {
        t: t2.state.value for t, t2 in b.tasks.items()
    }:
        diffs.append("task states differ")
    ab = {k: str(v.balance) for k, v in a.ledger.accounts.items()}
    bb = {k: str(v.balance) for k, v in b.ledger.accounts.items()}
    if ab != bb:
        diffs.append(f"ledger balances differ: {ab} vs {bb}")
    ar = {(k[0], k[1], round(v.mean, 9)) for k, v in a.reputation._reps.items()}
    br = {(k[0], k[1], round(v.mean, 9)) for k, v in b.reputation._reps.items()}
    if ar != br:
        diffs.append("reputation posteriors differ")
    aa = {(k, v.agent_id, str(v.pay)) for k, v in a.awards.items()}
    ba = {(k, v.agent_id, str(v.pay)) for k, v in b.awards.items()}
    if aa != ba:
        diffs.append("awards differ")
    return diffs
