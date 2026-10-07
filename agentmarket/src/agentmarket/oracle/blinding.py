"""Blinded judge inputs: strip forbidden metadata, keep an audit record.

Forbidden by protocol unless explicitly required: agent identity, model
identity, bid, market price, reputation score, allocation rank. Ground truth
is exposed only to the scorer function, never to an LLM judge prompt.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

FORBIDDEN = ("agent_id", "model", "bid", "price", "reputation", "rank")


@dataclass(frozen=True)
class JudgeInput:
    """Exactly what the evaluator saw (auditable)."""

    task_id: str
    skill: str
    task_view: dict[str, Any]
    result_view: dict[str, Any]
    rubric_version: str

    def to_dict(self) -> dict[str, Any]:
        """Serializable input record."""
        return asdict(self)


def _has_key(obj: Any, keys: tuple[str, ...]) -> str | None:
    """Deep key scan (forbidden fields must never be keys in judge views)."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in keys:
                return str(k)
            found = _has_key(v, keys)
            if found:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _has_key(v, keys)
            if found:
                return found
    return None


def blind(task: dict[str, Any], result: dict[str, Any],
          meta: dict[str, Any], rubric_version: str = "v1") -> JudgeInput:
    """Build a blinded input; raises if forbidden metadata leaks into views."""
    task_view = {"skill": task.get("skill"), "payload": task.get("payload")}
    result_view = {"output": result.get("output", result)}
    leaked_key = _has_key(task_view, FORBIDDEN) or _has_key(result_view, FORBIDDEN)
    if leaked_key:
        raise ValueError(f"forbidden key in judge views: {leaked_key}")
    blob = repr(task_view) + repr(result_view)
    for k in ("agent_id", "model"):  # string identifiers: value-level scan
        if k in meta and str(meta[k]) and str(meta[k]) in blob:
            raise ValueError(f"forbidden identifier leaked into judge views: {k}")
    return JudgeInput(task_id=str(task.get("id", meta.get("task_id", "?"))),
                      skill=str(task.get("skill", "?")), task_view=task_view,
                      result_view=result_view, rubric_version=rubric_version)
