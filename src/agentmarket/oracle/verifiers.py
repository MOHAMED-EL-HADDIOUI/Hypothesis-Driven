"""Tier-1 deterministic verifiers (spec §4)."""

from __future__ import annotations

import re
from typing import Any

from agentmarket.core.models import Task


def _sql_score(task: Task, result: dict[str, Any]) -> float:
    gold = task.payload.get("gold_rows")
    rows = result.get("rows")
    return 1.0 if rows == gold else 0.0


def _extraction_score(task: Task, result: dict[str, Any]) -> float:
    gold = task.payload.get("gold", {})
    got = result.get("fields", {})
    if not gold:
        return 1.0 if got == {} else 0.5
    hit = sum(1 for k, v in gold.items() if got.get(k) == v)
    return hit / len(gold)


def _code_score(task: Task, result: dict[str, Any]) -> float:
    tests = task.payload.get("tests", [])
    passed = result.get("passed", 0)
    return min(1.0, passed / len(tests)) if tests else 1.0


def _text_score(task: Task, result: dict[str, Any]) -> float:
    gold = str(task.payload.get("gold", ""))
    text = str(result.get("text", ""))
    if not gold:
        return 0.5
    return 1.0 if gold == text else (1.0 if re.search(re.escape(gold[:20]), text) else 0.0)


def verify(task: Task, result: dict[str, Any]) -> float:
    """Deterministic score in [0,1] per skill."""
    if task.skill == "sql":
        return _sql_score(task, result)
    if task.skill == "extraction":
        return _extraction_score(task, result)
    if task.skill == "code":
        return _code_score(task, result)
    return _text_score(task, result)
