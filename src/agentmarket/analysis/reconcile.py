"""Estimated-vs-actual cost reconciliation (supports H3 economics).

Reads a BudgetGuard audit trail (or live_run records) and reports variance
per task/kind plus totals. Estimated-only entries are labeled, never
presented as actuals.
"""

from __future__ import annotations

from typing import Any


def reconcile_audit(audit: list[dict[str, Any]], pricing_version: str) -> dict[str, Any]:
    """Per-task/kind estimated vs actual with variance and totals."""
    rows: list[dict[str, Any]] = []
    for e in audit:
        est, act = float(e.get("estimated", 0.0)), float(e.get("actual", 0.0))
        rows.append(
            {
                "task_id": e.get("task_id"),
                "kind": e.get("kind"),
                "estimated": est,
                "actual": act,
                "variance": act - est,
                "usage_known": bool(e.get("usage_known", True)),
                "billable": bool(e.get("billable", True)),
            }
        )
    tot_est = sum(r["estimated"] for r in rows)
    tot_act = sum(r["actual"] for r in rows)
    return {
        "pricing_version": pricing_version,
        "rows": rows,
        "total_estimated": tot_est,
        "total_actual": tot_act,
        "total_variance": tot_act - tot_est,
        "estimated_only": [r for r in rows if not r["usage_known"]],
    }


def reconcile_records(records: list[dict[str, Any]], pricing_version: str) -> dict[str, Any]:
    """Coarse reconciliation from live_run task records (model costs only)."""
    rows = [
        {
            "task_id": r.get("task_id"),
            "model": r.get("model"),
            "tier": r.get("tier"),
            "estimated": 0.0,
            "actual": float(r.get("actual_provider_cost_usd", 0.0)),
            "variance": float(r.get("actual_provider_cost_usd", 0.0)),
            "usage_known": r.get("tokens", {}).get("in", -1) >= 0,
            "billable": True,
        }
        for r in records
    ]
    return {
        "pricing_version": pricing_version,
        "rows": rows,
        "total_estimated": 0.0,
        "total_actual": sum(r["actual"] for r in rows),
        "total_variance": sum(r["actual"] for r in rows),
        "estimated_only": [r for r in rows if not r["usage_known"]],
    }
