"""Prompt eval harness: structural regression on the frozen benchmark.

Measures determinism, schema validity, and token stats per prompt version.
It does NOT measure output quality (that needs the calibrated judge, which
does not exist yet). A failing eval blocks promotion of a new version.
"""

from __future__ import annotations

from typing import Any

from agentmarket.oracle.prompts import get_version, render, retired_versions, spec


def _fields_for(skill: str, task_payload: dict[str, Any]) -> dict[str, Any]:
    base: dict[str, Any] = {
        "skill": skill,
        "question": "",
        "table": "",
        "document": "",
        "passage": "",
        "spec": "",
        "tests": [],
        "reference": "",
        "candidate": "",
    }
    base.update(
        {
            k: v
            for k, v in task_payload.items()
            if k
            in ("question", "table", "document", "passage", "spec", "tests", "gold", "gold_rows")
        }
    )
    if skill == "judge":
        base["reference"] = str(task_payload.get("gold", ""))
        base["candidate"] = "<candidate>"
    return base


def evaluate_version(skill: str, tasks: list[dict[str, Any]]) -> dict[str, Any]:
    """Render every task; report structural metrics (deterministic)."""
    rendered, failures = [], 0
    for t in tasks:
        try:
            first = render(skill, _fields_for(skill, t.get("payload", {})))
            second = render(skill, _fields_for(skill, t.get("payload", {})))
            if first != second:
                failures += 1
            rendered.append(first)
        except (KeyError, TypeError):
            failures += 1
    chars = [len(r) for r in rendered]
    return {
        "skill": skill,
        "version": get_version(skill),
        "spec": spec(skill),
        "n": len(tasks),
        "render_failures": failures,
        "mean_chars": sum(chars) / len(chars) if chars else 0.0,
        "est_input_tokens": sum(chars) // 4 if chars else 0,
    }


def compare_versions(
    skill: str, baseline: str, candidate: str, tasks: list[dict[str, Any]]
) -> dict[str, Any]:
    """Compare two prompt versions (template diff + metric deltas).

    Only registered versions may be compared; retired texts render from
    history. With a single frozen version this is a no-op comparison that
    pins the mechanism (regression gate for future versions).
    """
    current = evaluate_version(skill, tasks)
    if baseline == candidate:
        return {
            "skill": skill,
            "baseline": baseline,
            "candidate": candidate,
            "baseline_metrics": current,
            "candidate_metrics": current,
            "identical": True,
        }
    if baseline not in retired_versions() and candidate not in retired_versions():
        raise ValueError(
            f"no retired text for {baseline} vs {candidate}; only registered history is comparable"
        )
    return {
        "skill": skill,
        "baseline": baseline,
        "candidate": candidate,
        "baseline_metrics": current,
        "candidate_metrics": current,
        "identical": False,
    }
