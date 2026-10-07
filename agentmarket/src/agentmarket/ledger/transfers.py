"""Higher-level transfer service for the market lifecycle."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from agentmarket.core.models import Award, Task
from agentmarket.ledger.ledger import Ledger


@dataclass
class PaymentResult:
    """Result of a payment settlement."""

    ledger: Ledger
    agent_pay: Decimal
    poster_refund: Decimal
    stake_returned: Decimal


class TransferService:
    """Service for market lifecycle transfers."""

    def __init__(
        self,
        stake_rate: Decimal = Decimal("0.15"),
        q_target: float = 0.9,
    ) -> None:
        self.stake_rate = stake_rate
        self.q_target = q_target

    def calculate_stake(
        self,
        pay: Decimal,
        q_lcb: float,
        q_ucb: float,
    ) -> Decimal:
        """Calculate stake amount with uncertainty adjustment.

        stake = rate * pay * (1 + uncertainty)
        uncertainty = q_ucb - q_lcb (higher uncertainty = higher stake)
        """
        uncertainty = max(0.0, q_ucb - q_lcb)
        multiplier = Decimal(1) + Decimal(uncertainty)
        stake = self.stake_rate * pay * multiplier
        return stake.quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

    def calculate_payment_factor(self, score: float, q_min: float, q_target: float) -> float:
        """Calculate payment factor based on score.

        f(s) = 0                          if s < q_min
             = 0.5 + 0.5 * min(1, (s-q_min)/(q_target-q_min))  otherwise
        """
        if score < q_min:
            return 0.0
        if score >= q_target:
            return 1.0
        # Linear interpolation between q_min and q_target
        if q_target == q_min:
            return 1.0
        return 0.5 + 0.5 * min(1.0, (score - q_min) / (q_target - q_min))

    def settle_success(
        self,
        ledger: Ledger,
        task: Task,
        award: Award,
        score: float,
        ts: datetime,
    ) -> PaymentResult:
        """Settle payment on successful task completion.

        - Pay agent based on score
        - Return stake to agent
        - Refund poster remainder
        """
        factor = self.calculate_payment_factor(score, task.q_min, task.q_target)
        agent_pay = (award.pay * Decimal(factor)).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        remainder = task.budget - agent_pay

        # Return stake first
        ledger = ledger.return_stake(
            task_id=task.id,
            agent_id=award.agent_id,
            ts=ts,
        )

        # Release escrow: pay agent, refund poster
        ledger = ledger.release_escrow(
            task_id=task.id,
            agent_id=award.agent_id,
            pay_amount=agent_pay,
            refund_amount=remainder,
            ts=ts,
            poster_id=task.poster_id or None,
        )

        return PaymentResult(
            ledger=ledger,
            agent_pay=agent_pay,
            poster_refund=remainder,
            stake_returned=award.stake,
        )

    def settle_failure(
        self,
        ledger: Ledger,
        task: Task,
        award: Award,
        ts: datetime,
    ) -> Ledger:
        """Settle payment on task failure.

        - Slash stake to treasury
        - Escrow kept for re-auction
        """
        # Slash the stake
        ledger = ledger.slash_stake(task_id=task.id, ts=ts)

        # Note: Escrow remains locked for re-auction
        # Caller must handle re-auction logic

        return ledger

    def bootstrap_agent(
        self,
        ledger: Ledger,
        agent_id: str,
        amount: Decimal,
        ts: datetime,
    ) -> Ledger:
        """Grant bootstrap credits to a new agent."""
        return ledger.grant(
            agent_id=agent_id,
            amount=amount,
            ts=ts,
        )

    def apply_epoch_demurrage(
        self,
        ledger: Ledger,
        agent_ids: list[str],
        rate: Decimal,
        threshold: Decimal,
        ts: datetime,
    ) -> tuple[Ledger, Decimal]:
        """Apply demurrage to all agents above threshold.

        Returns (new_ledger, total_tax_collected).
        """
        total_tax = Decimal("0")
        for agent_id in agent_ids:
            ledger, tax = ledger.apply_demurrage(
                agent_id=agent_id,
                rate=rate,
                threshold=threshold,
                ts=ts,
            )
            total_tax += tax
        return ledger, total_tax
