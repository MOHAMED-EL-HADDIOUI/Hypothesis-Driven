"""Tests for LLM adapter, strategies, B2 router (fixtures only)."""

from decimal import Decimal

from agentmarket.agents.base import MarketView
from agentmarket.agents.llm_agent import LLMAgent
from agentmarket.agents.router import central_router_pick
from agentmarket.core.models import CapabilityCard, Task


def _task() -> Task:
    return Task(id="t1", skill="sql", budget=Decimal("100"), q_min=0.7, poster_id="p1")


def test_llm_agent_bids_with_fixture():
    card = CapabilityCard(skills={"sql": 0.9}, tier="small")
    agent = LLMAgent(id="a1", card=card, responses={"t1": '{"price": 40, "eta_s": 60}'})
    view = MarketView(skill_prices={"sql": 1.0}, resource_prices={}, balance=Decimal("1000"))
    bid = agent.decide_bid(_task(), view)
    assert bid is not None
    assert Decimal("0") <= bid.price <= _task().budget


def test_b2_picks_registered_agent():
    pick = central_router_pick(_task(), ["a1", "a2"], {"a1": 0.9, "a2": 0.5})
    assert pick in ["a1", "a2"]
    assert pick == "a1"
