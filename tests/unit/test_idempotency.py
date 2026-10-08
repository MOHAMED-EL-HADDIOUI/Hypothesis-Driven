"""Tests for settlement idempotency and concurrent budget safety."""

import threading

import pytest

pytestmark = pytest.mark.asyncio


async def _settled_lifecycle():
    from decimal import Decimal

    from agentmarket.core.models import Bid, Task
    from agentmarket.market.lifecycle import MarketLifecycle

    lc = MarketLifecycle(total_supply=Decimal("1000000"))
    lc.fund_poster("p", Decimal("1000"))
    lc.register_agent("a", {"sql": 0.9})
    await lc.post_task(Task(id="t", skill="sql", budget=Decimal("100"), q_min=0.5, poster_id="p"))
    await lc.open_auction("t")
    await lc.submit_bid(Bid(task_id="t", agent_id="a", price=Decimal("40"), eta_s=60.0))
    await lc.clear_auction("t", seed=1)
    await lc.submit_result("t", {"rows": [[1]]})
    await lc.evaluate_and_settle("t", 0.9)
    return lc


async def test_double_settlement_is_idempotent():
    lc = await _settled_lifecycle()
    before = {k: v.balance for k, v in lc.ledger.accounts.items()}
    await lc.evaluate_and_settle("t", 0.9)  # duplicate delivery
    after = {k: v.balance for k, v in lc.ledger.accounts.items()}
    assert before == after
    assert lc.tasks["t"].state.value == "settled"


async def test_double_bid_overwrites_without_economic_effect():
    from decimal import Decimal

    from agentmarket.core.models import Bid

    lc = await _settled_lifecycle()
    n_entries = len(lc.ledger.entries)
    await lc.submit_bid(Bid(task_id="t", agent_id="a", price=Decimal("41"), eta_s=60.0))
    assert len(lc.ledger.entries) == n_entries  # bids move no money


def test_concurrent_spend_never_exceeds_cap():
    from agentmarket.experiments.budget import BudgetGuard, BudgetExceededError

    guard = BudgetGuard(per_request=10.0, per_run=10.0, total=10.0, run_id="race")
    errors: list[str] = []

    def worker(i: int) -> None:
        try:
            guard.spend(f"t{i}", "model", estimated=1.0, actual=1.0)
        except BudgetExceededError as e:
            errors.append(str(e))

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert guard.total_spent <= 10.0, f"overspent: {guard.total_spent}"
    assert errors, "some spenders must have been refused"
