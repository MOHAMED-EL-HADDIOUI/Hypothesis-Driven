"""Tests for pricing controller."""

import pytest

from agentmarket.market.pricing import (
    PricingController,
    check_stability,
    step_size_sweep,
    update_resource_price,
    update_skill_price,
)


class TestPricingController:
    def test_basic_update(self):
        controller = PricingController(eta=0.15, ema=0.7, lo=0.2, hi=5.0)

        new_price = controller.update_skill_price(
            current_price=1.0,
            demand=10.0,
            supply=5.0,
        )

        # Excess demand should increase price
        assert new_price > 1.0
        assert 0.2 <= new_price <= 5.0

    def test_excess_supply_decreases_price(self):
        controller = PricingController()

        new_price = controller.update_skill_price(
            current_price=1.0,
            demand=5.0,
            supply=10.0,
        )

        # Excess supply should decrease price
        assert new_price < 1.0

    def test_bounds_enforced(self):
        controller = PricingController(lo=0.5, hi=2.0)

        # Try to push price below lo
        price = 1.0
        for _ in range(100):
            price = controller.update_skill_price(price, demand=1.0, supply=100.0)

        assert price >= 0.5

        # Try to push price above hi
        price = 1.0
        for _ in range(100):
            price = controller.update_skill_price(price, demand=100.0, supply=1.0)

        assert price <= 2.0

    def test_resource_pricing(self):
        controller = PricingController(kappa=0.5, target_util=0.7)

        # High utilization increases price
        new_price = controller.update_resource_price(
            current_price=1.0,
            utilization=0.9,
        )
        assert new_price > 1.0

        # Low utilization decreases price
        new_price = controller.update_resource_price(
            current_price=1.0,
            utilization=0.3,
        )
        assert new_price < 1.0


class TestPriceFunctions:
    def test_update_skill_price_basic(self):
        new_price = update_skill_price(
            current_price=1.0,
            demand=10.0,
            supply=5.0,
            eta=0.15,
            ema=0.7,
        )

        assert new_price > 1.0
        assert 0.2 <= new_price <= 5.0

    def test_update_resource_price_basic(self):
        new_price = update_resource_price(
            current_price=1.0,
            utilization=0.9,
            kappa=0.5,
            target_util=0.7,
        )

        # u - u* = 0.9 - 0.7 = 0.2
        # new = 1.0 * (1 + 0.5 * 0.2) = 1.1
        assert new_price == pytest.approx(1.1, 0.01)


class TestStability:
    def test_stable_demand(self):
        metrics = check_stability(
            lambda p, d, s: update_skill_price(p, d, s, eta=0.1, ema=0.8),
            initial_price=1.0,
            demand_pattern=[10.0] * 50,
            supply_pattern=[10.0] * 50,
            epochs=50,
        )

        # Stable demand should result in low CV
        assert metrics["cv"] < 0.2
        assert metrics["oscillation_count"] == 0

    def test_demand_shock_convergence(self):
        # Pattern: low demand -> shock -> recovery
        demand = [10.0] * 20 + [30.0] * 20 + [10.0] * 20
        supply = [10.0] * 60

        metrics = check_stability(
            lambda p, d, s: update_skill_price(p, d, s, eta=0.15, ema=0.7),
            initial_price=1.0,
            demand_pattern=demand,
            supply_pattern=supply,
            epochs=60,
        )

        # Shock raises mean price without oscillation; tail must re-stabilize
        assert metrics["oscillation_count"] == 0
        assert metrics["mean_price"] > 1.0
        assert metrics["max_price"] <= 5.0
        tail = check_stability(
            lambda p, d, s: update_skill_price(p, d, s, eta=0.15, ema=0.7),
            initial_price=metrics["max_price"],
            demand_pattern=[10.0] * 20,
            supply_pattern=[10.0] * 20,
            epochs=20,
        )
        assert tail["cv"] < 0.5

    def test_step_size_sweep_runs(self):
        results = step_size_sweep(
            eta_values=[0.1, 0.2],
            ema_values=[0.7, 0.9],
            epochs_per_phase=5,
        )

        assert len(results) == 4  # 2 * 2 combinations

        # Check structure
        for r in results:
            assert "eta" in r
            assert "ema" in r
            assert "cv" in r
            assert "stable" in r
