"""Market lifecycle state machine.

Implements POSTED → AUCTION_OPEN → AWARDED → EXECUTING → SUBMITTED →
EVALUATING → SETTLED / FAILED per spec §2.2. Wired to Ledger,
TransferService, ReputationStore and EventLog.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from agentmarket.core.clock import RealClock
from agentmarket.core.events import EventLog, EventType
from agentmarket.core.models import Award, Bid, CapabilityCard, Task, TaskState
from agentmarket.ledger.ledger import Ledger
from agentmarket.ledger.transfers import TransferService
from agentmarket.market.auction import ScoreWeights, clear_second_score
from agentmarket.obs import (
    auctions_failed_total,
    auctions_total,
    bids_submitted_total,
    settlements_total,
    tasks_created_total,
)
from agentmarket.reputation.reputation import ReputationStore


@dataclass
class MarketLifecycle:
    """Async lifecycle orchestrator (I/O only at edges)."""

    total_supply: Decimal = Decimal("1000000")
    weights: ScoreWeights = field(default_factory=ScoreWeights)
    stake_rate: Decimal = Decimal("0.15")
    q_target: float = 0.9
    run_id: str = "default"
    fast_path_queue: int = 3
    demurrage_rate: Decimal = Decimal("0.01")
    demurrage_threshold: Decimal = Decimal("5000")
    balance_cap: Decimal = Decimal("20000")
    poster_refill: Decimal = Decimal("500")
    ledger: Ledger = field(init=False)
    reputation: ReputationStore = field(init=False)
    transfers: TransferService = field(init=False)
    log: EventLog = field(init=False)
    clock: RealClock = field(init=False)
    tasks: dict[str, Task] = field(default_factory=dict, init=False)
    bids: dict[str, list[Bid]] = field(default_factory=dict, init=False)
    awards: dict[str, Award] = field(default_factory=dict, init=False)
    results: dict[str, dict[str, object]] = field(default_factory=dict, init=False)
    agent_status: dict[str, str] = field(default_factory=dict, init=False)
    skill_prices: dict[str, float] = field(default_factory=dict, init=False)
    repost_count: dict[str, int] = field(default_factory=dict, init=False)

    def __post_init__(self) -> None:
        self.ledger = Ledger(total_supply=self.total_supply)
        self.reputation = ReputationStore()
        self.transfers = TransferService(stake_rate=self.stake_rate, q_target=self.q_target)
        self.log = EventLog(run_id=self.run_id)
        self.clock = RealClock()
        self.skill_prices = {"sql": 1.0, "extraction": 1.0, "summarization": 1.0, "code": 1.0}

    def _now(self) -> datetime:
        return self.clock.now()

    async def post_task(self, task: Task) -> Task:
        ts = self._now()
        self.ledger = self.ledger.create_escrow(task.id, task.poster_id, task.budget, ts)
        task.state = TaskState.POSTED
        self.tasks[task.id] = task
        self.bids[task.id] = []
        self.log.append(
            ts, EventType.TASK_POSTED, {"task_id": task.id, "poster_id": task.poster_id,
                                        "skill": task.skill, "budget": task.budget,
                                        "q_min": task.q_min}
        )
        self.log.append(ts, EventType.ESCROW_LOCKED, {"task_id": task.id, "poster_id": task.poster_id,
                                                      "amount": task.budget})
        tasks_created_total.inc()
        return task

    async def open_auction(self, task_id: str) -> None:
        task = self.tasks[task_id]
        task.state = TaskState.AUCTION_OPEN
        self.log.append(self._now(), EventType.AUCTION_OPENED, {"task_id": task_id})

    async def submit_bid(self, bid: Bid) -> None:
        self.bids.setdefault(bid.task_id, []).append(bid)
        self.log.append(
            self._now(),
            EventType.BID_SUBMITTED,
            {"task_id": bid.task_id, "agent_id": bid.agent_id, "price": bid.price},
        )
        bids_submitted_total.inc()

    async def clear_auction(self, task_id: str, seed: int = 0) -> Award | None:
        task = self.tasks[task_id]
        ts = self._now()
        q_hat = {
            b.agent_id: self.reputation.get_quality(b.agent_id, task.skill, use_ucb=True)
            for b in self.bids.get(task_id, [])
        }
        result = clear_second_score(
            task, self.bids.get(task_id, []), q_hat, self.weights, seed=seed
        )
        self.log.append(
            ts,
            EventType.AUCTION_CLEARED,
            {"task_id": task_id, "winner_id": result.award.agent_id if result.award else None,
             "pay": result.award.pay if result.award else None, "seed": seed,
             "bids": [{"agent_id": b.agent_id, "price": b.price, "eta_s": b.eta_s}
                      for b in self.bids.get(task_id, [])]},
        )
        if result.award is None:
            auctions_failed_total.inc()
            return None
        rep = self.reputation.get_or_default(result.award.agent_id, task.skill)
        stake = self.transfers.calculate_stake(result.award.pay, rep.lcb(), rep.ucb())
        award = Award(
            task_id=task_id, agent_id=result.award.agent_id, pay=result.award.pay, stake=stake
        )
        self.ledger = self.ledger.stake(task_id, award.agent_id, stake, ts)
        self.awards[task_id] = award
        task.state = TaskState.EXECUTING
        self.log.append(
            ts, EventType.TASK_AWARDED, {"task_id": task_id, "agent_id": award.agent_id,
                                         "pay": award.pay, "stake": stake}
        )
        self.log.append(ts, EventType.STAKE_LOCKED, {"task_id": task_id, "agent_id": award.agent_id,
                                                     "amount": stake})
        auctions_total.inc()
        return award

    async def submit_result(self, task_id: str, result: dict[str, object]) -> None:
        self.results[task_id] = result
        self.tasks[task_id].state = TaskState.SUBMITTED
        self.log.append(self._now(), EventType.RESULT_SUBMITTED,
                        {"task_id": task_id, "result": result})

    async def evaluate_and_settle(self, task_id: str, score: float) -> None:
        task = self.tasks[task_id]
        if task.state in (TaskState.SETTLED, TaskState.FAILED, TaskState.EXPIRED):
            return  # idempotent: duplicate delivery changes nothing
        award = self.awards[task_id]
        ts = self._now()
        task.state = TaskState.EVALUATING
        rep = self.reputation.get_or_default(award.agent_id, task.skill)
        self.reputation.update(award.agent_id, task.skill, score, ts)
        _ = rep
        self.log.append(ts, EventType.EVALUATION_DONE, {"task_id": task_id, "score": score,
                                                            "agent_id": award.agent_id})
        if score >= task.q_min:
            out = self.transfers.settle_success(self.ledger, task, award, score, ts)
            self.ledger = out.ledger
            task.state = TaskState.SETTLED
            self.log.append(ts, EventType.STAKE_RETURNED,
                            {"task_id": task_id, "agent_id": award.agent_id})
            self.log.append(
                ts, EventType.PAYMENT_SETTLED, {"task_id": task_id, "agent_id": award.agent_id,
                                                "pay": out.agent_pay,
                                                "refund": out.poster_refund}
            )
            settlements_total.labels(outcome="success").inc()
        else:
            self.ledger = self.transfers.settle_failure(self.ledger, task, award, ts)
            task.state = TaskState.FAILED
            settlements_total.labels(outcome="failed").inc()
            self.log.append(ts, EventType.STAKE_SLASHED, {"task_id": task_id})
            self.log.append(ts, EventType.TASK_FAILED, {"task_id": task_id})

    async def fast_path_award(self, task_id: str, agent_id: str, price: Decimal) -> Award:
        """Posted-price fast path (spec §3.2): first qualified agent wins at P_s."""
        task = self.tasks[task_id]
        if price > task.budget:
            raise ValueError(f"fast-path price {price} exceeds budget {task.budget}")
        q = self.reputation.get_quality(agent_id, task.skill, use_ucb=True)
        if q < task.q_min:
            raise ValueError(f"agent {agent_id} quality {q} below q_min {task.q_min}")
        ts = self._now()
        rep = self.reputation.get_or_default(agent_id, task.skill)
        stake = self.transfers.calculate_stake(price, rep.lcb(), rep.ucb())
        self.ledger = self.ledger.stake(task_id, agent_id, stake, ts)
        award = Award(task_id=task_id, agent_id=agent_id, pay=price, stake=stake)
        self.awards[task_id] = award
        task.state = TaskState.EXECUTING
        self.log.append(ts, EventType.TASK_AWARDED, {"task_id": task_id, "agent_id": agent_id,
                                                     "pay": price, "stake": stake})
        self.log.append(ts, EventType.STAKE_LOCKED, {"task_id": task_id, "agent_id": agent_id,
                                                     "amount": stake})
        return award

    def fund_poster(self, poster_id: str, amount: Decimal, ref_task: str | None = None) -> None:
        """Fund a poster with an auditable grant event (replayable funding)."""
        ts = self._now()
        self.ledger = self.ledger.grant(poster_id, amount, ts,
                                        idem_key=f"fund_{poster_id}_{ref_task or 'seed'}")
        self.log.append(ts, EventType.GRANT_ISSUED, {"account": poster_id, "amount": amount,
                                                     "ref_task": ref_task})

    def register_agent(self, agent_id: str, skills: dict[str, float], tier: str = "small") -> None:
        """S4 join: capability-card prior + bootstrap grant + event."""
        card = CapabilityCard(skills=skills, tier=tier)
        ts = self._now()
        for skill in skills:
            rep = self.reputation.engine.initialize_from_card(agent_id, skill, card, ts)
            self.reputation._reps[(agent_id, skill)] = rep
        self.agent_status[agent_id] = "active"
        self.ledger = self.ledger.grant(agent_id, Decimal("1000"), ts,
                                        idem_key=f"grant_{agent_id}_bootstrap")
        self.log.append(ts, EventType.AGENT_REGISTERED, {"agent_id": agent_id,
                                                         "skills": skills, "tier": tier})
        self.log.append(ts, EventType.GRANT_ISSUED, {"account": agent_id,
                                                     "amount": Decimal("1000")})

    def freeze_agent(self, agent_id: str) -> None:
        """S4 leave / risk freeze: read-only detectors decide, this enforces."""
        self.agent_status[agent_id] = "frozen"
        self.log.append(self._now(), EventType.AGENT_FROZEN, {"agent_id": agent_id})

    async def repost_with_bump(self, task_id: str, bump: float = 0.10) -> None:
        """Re-auction with budget bump (spec §2.2); poster funds the delta."""
        task = self.tasks[task_id]
        n = self.repost_count.get(task_id, 0) + 1
        if n > 2:
            task.state = TaskState.EXPIRED
            self.log.append(self._now(), EventType.TASK_EXPIRED, {"task_id": task_id})
            return
        self.repost_count[task_id] = n
        extra = (task.budget * Decimal(str(bump))).quantize(Decimal("0.000001"))
        ts = self._now()
        self.ledger = self.ledger.transfer(
            task.poster_id,
            f"escrow:{task_id}",
            extra,
            "escrow_lock",
            ts,
            ref_task=task_id,
            idem_key=f"escrow_bump_{task_id}_{n}",
        )
        task.budget = task.budget + extra
        task.state = TaskState.POSTED
        self.bids[task_id] = []
        self.log.append(ts, EventType.ESCROW_LOCKED, {"task_id": task_id, "poster_id": task.poster_id,
                                                      "amount": extra, "bump": n})
        self.log.append(ts, EventType.TASK_REPOSTED, {"task_id": task_id, "budget": task.budget})

    def apply_epoch(
        self, agent_ids: list[str], poster_ids: list[str], ts: datetime | None = None
    ) -> None:
        """Monetary policy per epoch (spec §3.6): demurrage, refill, cap."""
        stamp = ts or self._now()
        for aid in agent_ids:
            self.ledger, taxed = self.ledger.apply_demurrage(
                aid, self.demurrage_rate, self.demurrage_threshold, stamp
            )
            if taxed > 0:
                self.log.append(stamp, EventType.DEMURRAGE_APPLIED,
                                {"agent_id": aid, "amount": taxed})
            bal = self.ledger.get_balance(aid)
            if bal > self.balance_cap:
                excess = bal - self.balance_cap
                self.ledger = self.ledger.transfer(
                    aid, "treasury", excess, "cap", stamp, idem_key=f"cap_{aid}_{stamp.timestamp()}"
                )
                self.log.append(stamp, EventType.CAP_APPLIED, {"agent_id": aid, "amount": excess})
        for pid in poster_ids:
            self.ledger = self.ledger.transfer(
                "treasury",
                pid,
                self.poster_refill,
                "grant",
                stamp,
                idem_key=f"refill_{pid}_{stamp.timestamp()}",
            )
            self.log.append(stamp, EventType.GRANT_ISSUED, {"account": pid,
                                                            "amount": self.poster_refill})
