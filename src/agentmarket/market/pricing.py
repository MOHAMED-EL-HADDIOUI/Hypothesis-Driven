"""Pricing controller for skill and resource prices.

See agentmarket-build-spec.md §3.4.

Key concepts:
- Skill prices: adapt to supply/demand imbalance
- Resource prices: congestion pricing
- EMA smoothing to prevent oscillation
- Oscillation guard: halve step size if sign flips 3x
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any


@dataclass
class PricingController:
    """Pricing controller with oscillation guard."""

    # Skill pricing parameters
    eta: float = 0.15  # Step size
    ema: float = 0.7  # EMA smoothing factor
    lo: float = 0.2  # Minimum price
    hi: float = 5.0  # Maximum price

    # Oscillation guard
    oscillation_threshold: int = 3  # Flips before halving
    min_eta: float = 0.01  # Minimum step size

    # Resource pricing parameters
    kappa: float = 0.5  # Congestion sensitivity
    target_util: float = 0.7  # Target utilization

    # State
    _excess_history: dict[str, list[float]] = field(default_factory=dict, repr=False)
    _current_eta: dict[str, float] = field(default_factory=dict, repr=False)

    def update_skill_price(
        self,
        current_price: float,
        demand: float,
        supply: float,
        skill: str = "default",
    ) -> float:
        """Update skill price based on supply/demand.

        Formula:
            excess = (demand - supply) / max(supply, 1)
            target = P * exp(eta * excess)
            P_new = ema * P + (1 - ema) * target

        Args:
            current_price: Current price for the skill
            demand: Number of open tasks + unmet demand
            supply: Number of free slots from qualified agents
            skill: Skill identifier for tracking history

        Returns:
            New price
        """
        # Calculate excess demand (no supply -> infinite excess).
        excess = (demand - supply) / supply if supply > 0 else demand

        # Get effective eta (may be reduced if oscillating)
        effective_eta = self._get_effective_eta(skill, excess)

        # Multiplicative update
        target = current_price * math.exp(effective_eta * excess)

        # EMA smoothing
        new_price = self.ema * current_price + (1 - self.ema) * target

        # Bounds
        new_price = max(self.lo, min(self.hi, new_price))

        return new_price

    def update_resource_price(
        self,
        current_price: float,
        utilization: float,
    ) -> float:
        """Update resource price based on utilization.

        Formula:
            lambda' = lambda * (1 + kappa * (u - u*))

        Args:
            current_price: Current resource price
            utilization: Current utilization [0, 1]

        Returns:
            New price
        """
        delta = self.kappa * (utilization - self.target_util)
        new_price = current_price * (1 + delta)

        # Keep within bounds
        return max(self.lo, min(self.hi, new_price))

    def _get_effective_eta(self, skill: str, excess: float) -> float:
        """Get effective step size, applying oscillation guard."""
        history = self._excess_history.get(skill, [])

        # Track excess sign history
        current_sign = 1 if excess > 0 else -1 if excess < 0 else 0

        # Check for oscillation
        if len(history) >= self.oscillation_threshold:
            last_signs = [
                1 if h > 0 else -1 if h < 0 else 0 for h in history[-self.oscillation_threshold :]
            ]
            if all(s != current_sign and s != 0 and current_sign != 0 for s in last_signs):
                # Oscillation detected - halve eta
                current_eta = self._current_eta.get(skill, self.eta)
                new_eta = max(current_eta / 2, self.min_eta)
                self._current_eta[skill] = new_eta

        # Update history
        if skill not in self._excess_history:
            self._excess_history[skill] = []
        self._excess_history[skill].append(excess)

        # Return effective eta
        return self._current_eta.get(skill, self.eta)

    def reset_oscillation_guard(self, skill: str | None = None) -> None:
        """Reset oscillation guard for a skill or all skills."""
        if skill is None:
            self._excess_history.clear()
            self._current_eta.clear()
        else:
            self._excess_history.pop(skill, None)
            self._current_eta.pop(skill, None)


def update_skill_price(
    current_price: float,
    demand: float,
    supply: float,
    eta: float = 0.15,
    ema: float = 0.7,
    lo: float = 0.2,
    hi: float = 5.0,
) -> float:
    """Pure function for skill price update.

    See agentmarket-build-spec.md §3.4.
    """
    excess = (demand - supply) / supply if supply > 0 else demand

    target = current_price * math.exp(eta * excess)
    new_price = ema * current_price + (1 - ema) * target
    return max(lo, min(hi, new_price))


def update_resource_price(
    current_price: float,
    utilization: float,
    kappa: float = 0.5,
    target_util: float = 0.7,
    lo: float = 0.2,
    hi: float = 5.0,
) -> float:
    """Pure function for resource price update."""
    delta = kappa * (utilization - target_util)
    new_price = current_price * (1 + delta)
    return max(lo, min(hi, new_price))


def check_stability(
    update_func: Callable[[float, float, float], float],
    initial_price: float = 1.0,
    demand_pattern: list[float] | None = None,
    supply_pattern: list[float] | None = None,
    epochs: int = 100,
) -> dict[str, float]:
    """Check price stability over a demand/supply pattern.

    Returns metrics: mean_price, std_price, cv, oscillation_count

    This is used for step-size sweep testing.
    """
    if demand_pattern is None:
        demand_pattern = [10.0] * epochs
    if supply_pattern is None:
        supply_pattern = [10.0] * epochs

    prices = [initial_price]
    current = initial_price

    for d, s in zip(demand_pattern, supply_pattern, strict=True):
        current = update_func(current, d, s)
        prices.append(current)

    mean_p = statistics.mean(prices)
    std_p = statistics.stdev(prices) if len(prices) > 1 else 0.0
    cv = std_p / mean_p if mean_p > 0 else 0.0

    # Count oscillations (sign changes in price differences)
    diffs = [prices[i + 1] - prices[i] for i in range(len(prices) - 1)]
    signs = [1 if d > 0 else -1 if d < 0 else 0 for d in diffs]
    oscillations = sum(
        1
        for i in range(len(signs) - 1)
        if signs[i] != 0 and signs[i + 1] != 0 and signs[i] != signs[i + 1]
    )

    return {
        "mean_price": mean_p,
        "std_price": std_p,
        "cv": cv,
        "oscillation_count": oscillations,
        "min_price": min(prices),
        "max_price": max(prices),
    }


def step_size_sweep(
    eta_values: list[float] | None = None,
    ema_values: list[float] | None = None,
    demand_shock: tuple[float, float, float] = (10.0, 30.0, 10.0),
    epochs_per_phase: int = 20,
) -> list[dict[str, Any]]:
    """Sweep step size parameters to find stable region.

    Args:
        eta_values: List of eta values to test
        ema_values: List of ema values to test
        demand_shock: (initial_demand, shock_demand, final_demand)
        epochs_per_phase: Epochs per phase

    Returns:
        List of results with eta, ema, stability metrics
    """
    if eta_values is None:
        eta_values = [0.05, 0.1, 0.15, 0.2, 0.3]
    if ema_values is None:
        ema_values = [0.5, 0.7, 0.8, 0.9]

    d_init, d_shock, d_final = demand_shock

    results = []
    for eta in eta_values:
        for ema in ema_values:
            # Build demand pattern: initial -> shock -> settle
            demand_pattern = (
                [d_init] * epochs_per_phase
                + [d_shock] * epochs_per_phase
                + [d_final] * epochs_per_phase
            )
            supply_pattern = [10.0] * len(demand_pattern)  # Fixed supply

            metrics = check_stability(
                partial(update_skill_price, eta=eta, ema=ema),
                demand_pattern=demand_pattern,
                supply_pattern=supply_pattern,
                epochs=len(demand_pattern),
            )

            results.append(
                {
                    "eta": eta,
                    "ema": ema,
                    **metrics,
                    "stable": metrics["cv"] < 0.5 and metrics["oscillation_count"] < 10,
                }
            )

    return results
