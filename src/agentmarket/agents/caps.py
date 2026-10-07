"""Spend caps + global kill switch (spec §11, §16 safety)."""

from __future__ import annotations

from dataclasses import dataclass, field


class KillSwitchError(Exception):
    """Raised when spend exceeds caps while kill_switch is armed."""


@dataclass
class SpendLedger:
    """Tracks USD spend per task and per run."""

    max_usd_per_task: float = 0.50
    max_usd_per_run: float = 25.0
    kill_switch: bool = True
    _by_task: dict[str, float] = field(default_factory=dict, init=False)
    _by_run: dict[str, float] = field(default_factory=dict, init=False)

    def charge(self, run_id: str, task_id: str, usd: float) -> float:
        """Charge spend; returns run total. Raises KillSwitchError on breach."""
        self._by_task[task_id] = self._by_task.get(task_id, 0.0) + usd
        self._by_run[run_id] = self._by_run.get(run_id, 0.0) + usd
        breach = (
            self._by_task[task_id] > self.max_usd_per_task
            or self._by_run[run_id] > self.max_usd_per_run
        )
        if breach and self.kill_switch:
            raise KillSwitchError(f"spend breach task={task_id} run={run_id}")
        return self._by_run[run_id]
