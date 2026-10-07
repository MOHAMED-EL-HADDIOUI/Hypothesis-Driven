"""Hypothesis property tests for the second-score auction (spec §15 step 5).

Invariants:
    - Winner has the maximum score among feasible bids.
    - Winner's ask <= pay <= budget.
    - Deterministic given a fixed seed.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from agentmarket.core.models import Bid, Task
from agentmarket.market.auction import ScoreWeights, calculate_score, clear_second_score

pytestmark = pytest.mark.property


def _task() -> Task:
    return Task(id="t", skill="sql", budget=Decimal("100"), q_min=0.5)


@given(
    st.lists(st.decimals(min_value=0, max_value=200, places=2), min_size=1, max_size=12),
    st.lists(
        st.floats(min_value=0, max_value=1, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=12,
    ),
)
def test_auction_invariants(prices: list[Decimal], qualities: list[float]) -> None:
    task = _task()
    n = min(len(prices), len(qualities))
    bids = [Bid(task_id="t", agent_id=f"a{i}", price=prices[i], eta_s=60.0) for i in range(n)]
    q = {f"a{i}": qualities[i] for i in range(n)}
    weights = ScoreWeights()
    result = clear_second_score(task, bids, q, weights, seed=7)

    if result.award is None:
        assert all(b.price > task.budget or q[b.agent_id] < task.q_min for b in bids)
        return

    win = result.award
    winner_bid = next(b for b in bids if b.agent_id == win.agent_id)
    # Payment must sit between the winner's ask and the task budget.
    assert win.pay >= winner_bid.price
    assert win.pay <= task.budget
    # winner feasible
    assert q[win.agent_id] >= task.q_min and winner_bid.price <= task.budget
    # winner has max score among feasible bids
    feasible = [
        (b, q[b.agent_id]) for b in bids if b.price <= task.budget and q[b.agent_id] >= task.q_min
    ]
    win_score = calculate_score(q[win.agent_id], winner_bid.price, winner_bid.eta_s, weights)
    max_score = max(calculate_score(qq, b.price, b.eta_s, weights) for b, qq in feasible)
    assert win_score == max_score


def test_deterministic_given_seed() -> None:
    task = _task()
    bids = [
        Bid(task_id="t", agent_id="x", price=Decimal("10"), eta_s=60.0),
        Bid(task_id="t", agent_id="y", price=Decimal("10"), eta_s=60.0),
    ]
    q = {"x": 0.9, "y": 0.9}
    r1 = clear_second_score(task, bids, q, ScoreWeights(), seed=5)
    r2 = clear_second_score(task, bids, q, ScoreWeights(), seed=5)
    assert r1.award is not None and r2.award is not None
    assert r1.award.agent_id == r2.award.agent_id
    assert r1.award.pay == r2.award.pay
