"""Second-score sealed bid auction mechanism.

See agentmarket-build-spec.md §3.1.

Key invariants:
    - Winner has max score among feasible bids
    - Ask <= pay <= budget
    - Deterministic given seed (tie-breaking)
    - Truthful bidding is (weakly) dominant
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from agentmarket.core.models import Award, Bid, Task
from agentmarket.core.rng import SeededRNG


@dataclass(frozen=True)
class ScoreWeights:
    """Weights for auction scoring.

    score = w_q * quality - w_c * price - w_t * eta
    """

    quality: float = 1.0
    cost: float = 0.5
    time: float = 0.002


@dataclass(frozen=True)
class AuctionResult:
    """Result of auction clearing."""

    award: Award | None  # None if no feasible bids
    runner_up_score: float  # For debugging
    reserve_score: float  # For debugging
    feasible_count: int  # Number of feasible bids


def calculate_score(
    quality: float,
    price: Decimal,
    eta: float,
    weights: ScoreWeights,
) -> float:
    """Calculate bid score.

    Higher score is better. Quality is estimated from reputation.
    """
    price_float = float(price)
    return weights.quality * quality - weights.cost * price_float - weights.time * eta


def calculate_reserve_score(
    q_min: float,
    price: Decimal,
    eta: float,
    weights: ScoreWeights,
) -> float:
    """Calculate reserve bidder score."""
    return calculate_score(q_min, price, eta, weights)


def clear_second_score(
    task: Task,
    bids: list[Bid],
    quality_estimates: dict[str, float],
    weights: ScoreWeights,
    reserve_price: Decimal | None = None,
    reserve_eta: float = 3600.0,  # 1 hour default reserve
    seed: int = 0,
) -> AuctionResult:
    """Clear a second-score sealed bid auction.

    Algorithm:
        1. Filter feasible bids (price <= budget, quality >= q_min)
        2. Score each bid
        3. Winner = argmax score (deterministic tie-breaking)
        4. Payment = price where winner's score = runner-up's score
        5. Clamp payment to [ask, budget]

    Args:
        task: The task being auctioned
        bids: List of bids from agents
        quality_estimates: Map of agent_id -> estimated quality
        weights: Scoring weights
        reserve_price: Virtual reserve bidder price (default: task.budget)
        reserve_eta: Virtual reserve bidder ETA
        seed: For deterministic tie-breaking

    Returns:
        AuctionResult with award or None if no feasible bids
    """
    if not bids:
        return AuctionResult(
            award=None,
            runner_up_score=0.0,
            reserve_score=0.0,
            feasible_count=0,
        )

    # Calculate reserve score
    reserve_price_val = reserve_price if reserve_price is not None else task.budget
    reserve_score = calculate_reserve_score(
        task.q_min,
        reserve_price_val,
        reserve_eta,
        weights,
    )

    # Filter feasible bids
    feasible: list[tuple[Bid, float, float]] = []  # (bid, quality, score)
    for bid in bids:
        quality = quality_estimates.get(bid.agent_id, 0.5)

        # Feasibility checks
        if bid.price > task.budget:
            continue
        if quality < task.q_min:
            continue

        score = calculate_score(quality, bid.price, bid.eta_s, weights)
        feasible.append((bid, quality, score))

    if not feasible:
        return AuctionResult(
            award=None,
            runner_up_score=0.0,
            reserve_score=reserve_score,
            feasible_count=0,
        )

    # Sort by score descending, with deterministic tie-breaking
    # Tie-breaker: agent_id hash combined with seed
    def tiebreak_key(item: tuple[Bid, float, float]) -> tuple[float, int]:
        bid, _quality, score = item
        # Deterministic tie-breaking using seed
        tiebreak = hash((bid.agent_id, task.id, seed)) % (2**31)
        return (-score, tiebreak)  # Negative for descending

    feasible.sort(key=tiebreak_key)

    # Winner is first
    win_bid, win_quality, _win_score = feasible[0]

    # Runner-up is second-best or reserve
    if len(feasible) > 1:
        _, _, runner_score = feasible[1]
    else:
        runner_score = reserve_score

    runner_score = max(runner_score, reserve_score)

    # Calculate second-score payment: solve the runner-up score for pay.
    if weights.cost == 0:
        # No cost weight - just pay ask
        pay = win_bid.price
    else:
        pay_float = (
            weights.quality * win_quality - weights.time * win_bid.eta_s - runner_score
        ) / weights.cost
        pay = Decimal(str(pay_float))

    # Clamp payment
    pay = max(pay, win_bid.price)  # At least ask
    pay = min(pay, task.budget)  # At most budget

    # Ensure non-negative
    pay = max(pay, Decimal("0"))

    award = Award(
        task_id=task.id,
        agent_id=win_bid.agent_id,
        pay=pay,
        stake=Decimal("0"),  # Filled in later by TransferService
    )

    return AuctionResult(
        award=award,
        runner_up_score=runner_score,
        reserve_score=reserve_score,
        feasible_count=len(feasible),
    )


def check_truthful_bidding_incentive(
    true_cost: Decimal,
    competitor_bids: list[Decimal],
    quality: float,
    eta: float,
    weights: ScoreWeights,
    budget: Decimal,
) -> dict[Decimal, float]:
    """Check that truthful bidding is incentive-compatible.

    Returns map of bid -> expected utility.
    Incentive-compatible means bid=true_cost has highest (or tied) utility.

    This is a verification helper for Monte Carlo testing.
    """
    rng = SeededRNG(seed=42)

    utilities: dict[Decimal, float] = {}
    test_bids = [
        true_cost * Decimal("0.5"),
        true_cost * Decimal("0.8"),
        true_cost,
        true_cost * Decimal("1.2"),
        true_cost * Decimal("1.5"),
    ]

    for bid in test_bids:
        if bid > budget:
            continue

        # Calculate probability of winning
        my_score = calculate_score(quality, bid, eta, weights)

        win_count = 0
        total_profit = 0.0

        for _ in range(1000):  # Monte Carlo
            # Sample competitor qualities
            comp_scores = []
            for comp_price in competitor_bids:
                comp_quality = 0.5 + rng.random() * 0.3  # Random quality
                comp_eta = 60 + rng.random() * 120
                comp_score = calculate_score(comp_quality, comp_price, comp_eta, weights)
                comp_scores.append(comp_score)

            # Do I win?
            if all(my_score > cs for cs in comp_scores):
                win_count += 1
                # Second-score payment
                if comp_scores:
                    runner_score = max(comp_scores)
                else:
                    runner_score = calculate_score(0.5, budget, 3600, weights)

                # Calculate payment
                pay_float = (
                    weights.quality * quality - weights.time * eta - runner_score
                ) / weights.cost
                pay = max(Decimal(str(pay_float)), bid)
                pay = min(pay, budget)

                profit = float(pay) - float(true_cost)
                total_profit += profit

        expected_utility = total_profit / 1000 if win_count > 0 else 0.0
        utilities[bid] = expected_utility

    return utilities
