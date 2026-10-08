"""Execution-mode safety gate: non-live modes make zero external requests."""

from __future__ import annotations

from typing import Any


class LiveNotReadyError(Exception):
    """Live execution refused: configuration incomplete or unsafe."""


def require_live_ready(cfg: dict[str, Any]) -> None:
    """Raise unless live config is complete AND explicitly confirmed.

    Refuses: null provider/models/pricing/budget/benchmark/protocol, dry_run
    left on, missing explicit live confirmation flag.
    """
    if cfg.get("mode") != "live":
        return
    provider = cfg.get("provider", {}) or {}
    models = cfg.get("models", {}) or {}
    pricing = cfg.get("pricing", {}) or {}
    budget = cfg.get("budget", {}) or {}
    exp = cfg.get("experiment", {}) or {}
    missing = [
        k
        for k, v in {
            "provider.name": provider.get("name"),
            "models": models or None,
            "pricing.version": pricing.get("version"),
            "budget.max_usd_per_run": budget.get("max_usd_per_run"),
            "budget.max_usd_total": budget.get("max_usd_total"),
            "experiment.benchmark": exp.get("benchmark"),
            "experiment.protocol_version": exp.get("protocol_version"),
        }.items()
        if v is None
    ]
    if any(not (m or {}).get("model") for m in models.values()):
        missing.append("models.*.model")
    if missing:
        raise LiveNotReadyError(f"live blocked, missing: {missing}")
    if exp.get("dry_run", True):
        raise LiveNotReadyError("live blocked: dry_run still on")
    if not cfg.get("confirm_live_spend", False):
        raise LiveNotReadyError("live blocked: explicit confirm_live_spend required")
