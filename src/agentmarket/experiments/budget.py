"""Hard budget guard: pre-request estimate gate + post-request actuals + audit.

Composes (not replaces) agents.caps.SpendLedger for per-task/per-run caps;
adds global experiment budget, estimate-before-call semantics, and an
append-only audit trail covering model, judge, retry, tool, failed-billable,
and partial-usage spend.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from agentmarket.agents.caps import KillSwitchError, SpendLedger


class BudgetExceededError(Exception):
    """Spend refused or run must terminate safely."""


@dataclass
class BudgetGuard:
    """Fail-closed budget enforcement with auditable trail."""

    per_request: float = 1.0
    per_run: float = 25.0
    total: float = 25.0
    run_id: str = "run"
    kill_switch: bool = True
    ledger: SpendLedger = field(init=False)
    _audit: list[dict[str, Any]] = field(default_factory=list, init=False)
    _spent_total: float = field(default=0.0, init=False)
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def __post_init__(self) -> None:
        self.ledger = SpendLedger(
            max_usd_per_task=self.per_request,
            max_usd_per_run=self.per_run,
            kill_switch=self.kill_switch,
        )

    def check_estimate(self, estimated_usd: float) -> None:
        """Pre-request gate: refuse when remaining budget is insufficient."""
        if estimated_usd > self.per_request:
            raise BudgetExceededError(
                f"estimate {estimated_usd} over per-request {self.per_request}"
            )
        if self._spent_total + estimated_usd > self.total:
            raise BudgetExceededError("global budget would be exceeded")
        # per-run headroom checked against ledger via a zero charge probe
        run_total = self.ledger._by_run.get(self.run_id, 0.0)
        if run_total + estimated_usd > self.per_run:
            raise BudgetExceededError("per-run budget would be exceeded")

    def record_actual(
        self,
        task_id: str,
        kind: str,
        estimated: float,
        actual: float,
        billable: bool = True,
        usage_known: bool = True,
    ) -> float:
        """Post-request booking. Unknown usage fails closed (charged at cap)."""
        charged = self.per_request if not usage_known else actual
        if not billable:
            charged = 0.0
        self._spent_total += charged
        entry = {
            "ts": datetime.now(UTC).isoformat(),
            "run_id": self.run_id,
            "task_id": task_id,
            "kind": kind,
            "estimated": estimated,
            "actual": actual,
            "charged": charged,
            "billable": billable,
            "usage_known": usage_known,
        }
        self._audit.append(entry)
        try:
            self.ledger.charge(self.run_id, f"{task_id}:{kind}", charged)
        except KillSwitchError as e:
            raise BudgetExceededError(str(e)) from e
        if self._spent_total >= self.total and self.kill_switch:
            raise BudgetExceededError("global budget exhausted: terminate safely")
        return self._spent_total

    def spend(
        self,
        task_id: str,
        kind: str,
        estimated: float,
        actual: float,
        billable: bool = True,
        usage_known: bool = True,
    ) -> float:
        """Atomic check-then-book (TOCTOU-safe for concurrent spenders)."""
        with self._lock:
            self.check_estimate(estimated)
            return self.record_actual(
                task_id, kind, estimated, actual, billable=billable, usage_known=usage_known
            )

    @property
    def total_spent(self) -> float:
        """Total booked spend across all tasks/kinds."""
        return self._spent_total

    def audit_log(self) -> list[dict[str, Any]]:
        """Append-only spend trail (returns a copy)."""
        return list(self._audit)
