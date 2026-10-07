"""Core domain models for AgentMarket."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from math import sqrt
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AccountKind(StrEnum):
    """Account types in the ledger."""

    AGENT = "agent"
    POSTER = "poster"
    ESCROW = "escrow"
    STAKE = "stake"
    TREASURY = "treasury"


class TaskState(StrEnum):
    """Task lifecycle states."""

    POSTED = "posted"
    AUCTION_OPEN = "auction_open"
    AWARDED = "awarded"
    EXECUTING = "executing"
    SUBMITTED = "submitted"
    EVALUATING = "evaluating"
    SETTLED = "settled"
    FAILED = "failed"
    REPOSTED = "reposted"
    EXPIRED = "expired"


class AgentStatus(StrEnum):
    """Agent runtime status."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    FROZEN = "frozen"


@dataclass(frozen=True)
class Account:
    """A ledger account.

    Invariants:
        - balance >= 0 for non-treasury accounts
        - kind is one of AccountKind
    """

    id: str
    kind: AccountKind
    balance: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        if self.kind != AccountKind.TREASURY and self.balance < 0:
            msg = f"Account {self.id} has negative balance: {self.balance}"
            raise ValueError(msg)


@dataclass(frozen=True)
class LedgerEntry:
    """Double-entry ledger record.

    Invariants:
        - amount > 0
        - src != dst
        - idem_key is unique
    """

    id: int | None  # None until persisted
    ts: datetime
    src: str
    dst: str
    amount: Decimal
    reason: str
    ref_task: str | None
    idem_key: str

    def __post_init__(self) -> None:
        if self.amount <= 0:
            msg = f"LedgerEntry amount must be positive, got {self.amount}"
            raise ValueError(msg)
        if self.src == self.dst:
            msg = f"Source and destination must differ: {self.src}"
            raise ValueError(msg)


@dataclass(frozen=True)
class Reputation:
    """Beta distribution parameters for agent reputation on a skill.

    The Beta distribution Beta(α, β) represents belief about quality.
    Mean = α / (α + β)
    """

    agent_id: str
    skill: str
    alpha: float = 1.0
    beta: float = 1.0
    updated_at: datetime | None = None

    @property
    def n_observations(self) -> float:
        """Effective number of observations (α + β - 2 from prior)."""
        return self.alpha + self.beta - 2.0

    @property
    def mean(self) -> float:
        """Expected quality (posterior mean)."""
        if self.alpha + self.beta == 0:
            return 0.5
        return self.alpha / (self.alpha + self.beta)

    def ucb(self, c: float = 1.0) -> float:
        """Upper confidence bound for optimistic selection."""
        n = self.alpha + self.beta
        if n == 0:
            return 1.0
        m = self.alpha / n
        sd = sqrt(self.alpha * self.beta / (n * n * (n + 1)))
        return min(1.0, m + c * sd)

    def lcb(self, c: float = 1.0) -> float:
        """Lower confidence bound for conservative estimates (e.g., staking)."""
        n = self.alpha + self.beta
        if n == 0:
            return 0.0
        m = self.alpha / n
        sd = sqrt(self.alpha * self.beta / (n * n * (n + 1)))
        return max(0.0, m - c * sd)


@dataclass(frozen=True)
class Bid:
    """Agent bid for a task.

    Invariants:
        - price >= 0
        - eta_s >= 0 (estimated time in seconds)
    """

    task_id: str
    agent_id: str
    price: Decimal
    eta_s: float  # Estimated time in seconds

    def __post_init__(self) -> None:
        if self.price < 0:
            msg = f"Bid price must be non-negative, got {self.price}"
            raise ValueError(msg)
        if self.eta_s < 0:
            msg = f"Bid eta must be non-negative, got {self.eta_s}"
            raise ValueError(msg)


@dataclass(frozen=True)
class Award:
    """Task award to winning bidder.

    Invariants:
        - ask <= pay <= budget (from task)
    """

    task_id: str
    agent_id: str
    pay: Decimal
    stake: Decimal
    awarded_at: datetime | None = None


class CapabilityCard(BaseModel):
    """Agent capability declaration.

    This is the agent's claim about what it can do.
    Reputation overrides claims based on evidence.
    """

    model_config = ConfigDict(frozen=True)

    skills: dict[str, float] = Field(default_factory=dict)
    # skill -> claimed quality [0,1]
    tier: str = "small"  # Model tier (tiny/small/mid/large)
    max_concurrent: int = 1

    @model_validator(mode="after")
    def validate_skills(self) -> Self:
        for skill, quality in self.skills.items():
            if not 0 <= quality <= 1:
                msg = f"Quality for {skill} must be in [0,1], got {quality}"
                raise ValueError(msg)
        return self


@dataclass
class Agent:
    """Agent runtime state."""

    id: str
    name: str
    tier: str
    card: CapabilityCard
    status: AgentStatus = AgentStatus.ACTIVE
    balance: Decimal = Decimal("0")


@dataclass
class Task:
    """Task domain model.

    Invariants:
        - budget > 0
        - 0 <= q_min <= 1
        - deadline_s > 0
    """

    id: str
    skill: str
    payload: dict[str, Any] = field(default_factory=dict)
    budget: Decimal = Decimal("100")
    q_min: float = 0.7  # Minimum quality threshold
    q_target: float = 0.9  # Target quality for full payment
    deadline_s: int = 300  # Deadline in seconds
    poster_id: str = ""
    state: TaskState = TaskState.POSTED
    created_at: datetime | None = None
    value: float = 1.0  # Value multiplier for welfare calculation

    def __post_init__(self) -> None:
        if self.budget <= 0:
            msg = f"Task budget must be positive, got {self.budget}"
            raise ValueError(msg)
        if not 0 <= self.q_min <= 1:
            msg = f"q_min must be in [0,1], got {self.q_min}"
            raise ValueError(msg)
        if not 0 <= self.q_target <= 1:
            msg = f"q_target must be in [0,1], got {self.q_target}"
            raise ValueError(msg)
        if self.deadline_s <= 0:
            msg = f"deadline_s must be positive, got {self.deadline_s}"
            raise ValueError(msg)
