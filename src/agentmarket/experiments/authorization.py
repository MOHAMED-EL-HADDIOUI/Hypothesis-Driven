"""Scope authorization: pilot-only vs main-experiment gating.

Policy (frozen intent, code-enforced):
- not approved -> denied (always)
- pilot scope: original-v1 AND task set within the frozen 10-task pilot
  manifest AND no adversaries -> "pilot"
- main scope: full approval AND passing pilot acceptance AND checksum/protocol
  OK AND (full original-v1 | replication-v1 | H5-with-adversaries) -> scope name
Approval alone NEVER yields main scope.
"""

from __future__ import annotations

from typing import Any

from agentmarket.experiments.approval import is_fully_approved
from agentmarket.experiments.pilot import select_pilot_tasks


class ScopeDeniedError(Exception):
    """Requested scope exceeds authorization: execution refused."""


def pilot_task_ids(benchmark: str = "original-v1") -> list[str]:
    """Frozen pilot task IDs (deterministic, pre-model-behavior)."""
    return [t["id"] for t in select_pilot_tasks(benchmark)]


def is_main_allowed(approval_ok: bool, acceptance: dict[str, Any] | None) -> bool:
    """Main requires scientific approval AND a passing acceptance artifact."""
    return bool(approval_ok and isinstance(acceptance, dict) and acceptance.get("pass") is True)


def authorize_scope(
    approval: dict[str, Any],
    benchmark: str,
    task_ids: list[str],
    acceptance: dict[str, Any] | None = None,
    adversaries: bool = False,
    checksum_ok: bool = True,
    protocol_ok: bool = True,
) -> str:
    """Return the authorized scope or raise ScopeDeniedError."""
    if not is_fully_approved(approval):
        raise ScopeDeniedError("approval manifest not fully approved")
    if not checksum_ok:
        raise ScopeDeniedError("benchmark checksum invalid")
    if not protocol_ok:
        raise ScopeDeniedError("protocol hash mismatch")
    ids = set(task_ids)
    if (
        benchmark == "original-v1"
        and not adversaries
        and ids
        and ids <= set(pilot_task_ids("original-v1"))
        and len(ids) <= 10
    ):
        return "pilot"
    if acceptance is not None and not (isinstance(acceptance, dict) and "pass" in acceptance):
        raise ScopeDeniedError("malformed pilot acceptance artifact")
    if is_main_allowed(True, acceptance):
        if adversaries:
            return "h5"
        if benchmark in ("original-v1", "replication-v1") and len(ids) > 10:
            return "main"
        raise ScopeDeniedError("main scope requires a full benchmark task set")
    raise ScopeDeniedError("scope denied: pilot acceptance required before main")
