"""Reputation system with Beta distribution posteriors.

See agentmarket-build-spec.md §3.5.

Key concepts:
- Beta(α, β) represents belief about quality
- UCB for optimistic selection (cold start handling)
- LCB for conservative estimates (staking)
- Decay factor keeps ~50 effective observations
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from agentmarket.core.models import CapabilityCard, Reputation


@dataclass
class ReputationEngine:
    """In-memory reputation store.

    Maps (agent_id, skill) -> Reputation.
    Pure functions - state passed in and out.
    """

    gamma: float = 0.98  # Decay factor
    prior_strength_k: float = 4.0  # Strength of capability card prior
    ucb_c: float = 1.0  # UCB exploration parameter

    def initialize_from_card(
        self,
        agent_id: str,
        skill: str,
        card: CapabilityCard,
        ts: datetime | None = None,
    ) -> Reputation:
        """Initialize reputation from capability card claim.

        Prior: α0 = k * claim, β0 = k * (1 - claim)
        Evidence overrides claims quickly.
        """
        claimed_quality = card.skills.get(skill, 0.5)
        alpha = self.prior_strength_k * claimed_quality
        beta = self.prior_strength_k * (1 - claimed_quality)

        return Reputation(
            agent_id=agent_id,
            skill=skill,
            alpha=alpha,
            beta=beta,
            updated_at=ts,
        )

    def update(
        self,
        rep: Reputation,
        score: float,
        ts: datetime | None = None,
    ) -> Reputation:
        """Update reputation with new score.

        Update rule: α' = γ*α + score, β' = γ*β + (1 - score)
        """
        new_alpha = self.gamma * rep.alpha + score
        new_beta = self.gamma * rep.beta + (1 - score)

        return Reputation(
            agent_id=rep.agent_id,
            skill=rep.skill,
            alpha=new_alpha,
            beta=new_beta,
            updated_at=ts or rep.updated_at,
        )

    def get_quality_estimate(
        self,
        rep: Reputation,
        use_ucb: bool = False,
        use_lcb: bool = False,
    ) -> float:
        """Get quality estimate for an agent.

        - Default: posterior mean
        - UCB: optimistic for selection
        - LCB: conservative for staking
        """
        if use_ucb:
            return rep.ucb(self.ucb_c)
        elif use_lcb:
            return rep.lcb(self.ucb_c)
        else:
            return rep.mean

    def get_uncertainty(self, rep: Reputation) -> float:
        """Get uncertainty (UCB - LCB) for stake sizing."""
        return rep.ucb(self.ucb_c) - rep.lcb(self.ucb_c)


def initialize_from_card(
    agent_id: str,
    skill: str,
    card: CapabilityCard,
    prior_strength_k: float = 4.0,
    ts: datetime | None = None,
) -> Reputation:
    """Initialize reputation from capability card (standalone function)."""
    claimed_quality = card.skills.get(skill, 0.5)
    alpha = prior_strength_k * claimed_quality
    beta = prior_strength_k * (1 - claimed_quality)

    return Reputation(
        agent_id=agent_id,
        skill=skill,
        alpha=alpha,
        beta=beta,
        updated_at=ts,
    )


def update_reputation(
    rep: Reputation,
    score: float,
    gamma: float = 0.98,
    ts: datetime | None = None,
) -> Reputation:
    """Update reputation with decay (standalone function).

    Args:
        rep: Current reputation
        score: New score in [0, 1]
        gamma: Decay factor (keeps ~50 effective observations)
        ts: Timestamp

    Returns:
        Updated reputation
    """
    new_alpha = gamma * rep.alpha + score
    new_beta = gamma * rep.beta + (1 - score)

    return Reputation(
        agent_id=rep.agent_id,
        skill=rep.skill,
        alpha=new_alpha,
        beta=new_beta,
        updated_at=ts or rep.updated_at,
    )


def q_bounds(rep: Reputation, c: float = 1.0) -> tuple[float, float]:
    """Get confidence bounds for reputation.

    Args:
        rep: Reputation to evaluate
        c: Confidence parameter

    Returns:
        (lcb, ucb) tuple
    """
    return (rep.lcb(c), rep.ucb(c))


class ReputationStore:
    """In-memory store for agent reputations by skill."""

    def __init__(self, engine: ReputationEngine | None = None) -> None:
        self.engine = engine or ReputationEngine()
        self._reps: dict[tuple[str, str], Reputation] = {}

    def get(self, agent_id: str, skill: str) -> Reputation | None:
        """Get reputation for agent on skill."""
        return self._reps.get((agent_id, skill))

    def get_or_default(
        self,
        agent_id: str,
        skill: str,
        card: CapabilityCard | None = None,
        ts: datetime | None = None,
    ) -> Reputation:
        """Get reputation, initializing from card if not exists."""
        key = (agent_id, skill)
        if key not in self._reps:
            if card is None:
                # Create neutral prior
                self._reps[key] = Reputation(agent_id=agent_id, skill=skill)
            else:
                self._reps[key] = self.engine.initialize_from_card(agent_id, skill, card, ts)
        return self._reps[key]

    def update(
        self,
        agent_id: str,
        skill: str,
        score: float,
        ts: datetime | None = None,
    ) -> Reputation:
        """Update reputation with new score."""
        key = (agent_id, skill)
        current = self._reps.get(key)
        if current is None:
            # Create with neutral prior and update
            current = Reputation(agent_id=agent_id, skill=skill)
        updated = self.engine.update(current, score, ts)
        self._reps[key] = updated
        return updated

    def get_quality(
        self,
        agent_id: str,
        skill: str,
        use_ucb: bool = False,
    ) -> float:
        """Get quality estimate for agent on skill."""
        rep = self.get(agent_id, skill)
        if rep is None:
            # Cold start: return optimistic value
            return 0.7 if use_ucb else 0.5
        return self.engine.get_quality_estimate(rep, use_ucb=use_ucb)

    def get_all_for_agent(self, agent_id: str) -> dict[str, Reputation]:
        """Get all reputations for an agent."""
        return {skill: rep for (aid, skill), rep in self._reps.items() if aid == agent_id}

    def get_all_for_skill(self, skill: str) -> dict[str, Reputation]:
        """Get all agent reputations for a skill."""
        return {agent_id: rep for (agent_id, sk), rep in self._reps.items() if sk == skill}
