"""Live-run configuration contract: fails closed on missing values."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class LiveConfig:
    """Validated live configuration (nulls forbidden in live mode)."""

    mode: str = "fixture"
    provider_name: str | None = None
    models: dict[str, dict[str, Any]] = field(default_factory=dict)
    pricing_version: str | None = None
    pricing_table: dict[str, Any] = field(default_factory=dict)
    max_usd_per_run: float | None = None
    max_usd_total: float | None = None
    benchmark: str | None = None
    protocol_version: str | None = None
    seed: int = 1
    dry_run: bool = True

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> LiveConfig:
        """Parse; raises ValueError on unknown mode or live-with-nulls."""
        mode = str(d.get("mode", "fixture"))
        if mode not in ("fixture", "mock", "dry-run", "live"):
            raise ValueError(f"unknown mode {mode}")
        provider = d.get("provider", {}) or {}
        models = d.get("models", {}) or {}
        budget = d.get("budget", {}) or {}
        exp = d.get("experiment", {}) or {}
        pricing = d.get("pricing", {}) or {}
        cfg = cls(
            mode=mode,
            provider_name=provider.get("name"),
            models={k: dict(v or {}) for k, v in models.items()},
            pricing_version=pricing.get("version"),
            pricing_table={k: v for k, v in pricing.items() if k != "version"},
            max_usd_per_run=budget.get("max_usd_per_run"),
            max_usd_total=budget.get("max_usd_total"),
            benchmark=exp.get("benchmark"),
            protocol_version=exp.get("protocol_version"),
            seed=int(exp.get("seed", 1)),
            dry_run=bool(exp.get("dry_run", mode != "live")),
        )
        if mode == "live":
            missing = [
                name
                for name, val in (
                    ("provider.name", cfg.provider_name),
                    ("models", cfg.models or None),
                    ("pricing.version", cfg.pricing_version),
                    ("budget.max_usd_per_run", cfg.max_usd_per_run),
                    ("budget.max_usd_total", cfg.max_usd_total),
                    ("experiment.benchmark", cfg.benchmark),
                    ("experiment.protocol_version", cfg.protocol_version),
                )
                if val is None
            ]
            if any(not m.get("model") for m in cfg.models.values()):
                missing.append("models.*.model")
            if missing:
                raise ValueError(f"live mode blocked, missing: {missing}")
        return cfg
