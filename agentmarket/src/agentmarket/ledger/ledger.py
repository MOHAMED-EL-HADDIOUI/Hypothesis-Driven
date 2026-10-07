"""Double-entry ledger implementation.

Invariants (must hold at all times):
    1. Conservation: sum of all balances + escrows = total supply (M)
    2. Non-negativity: all account balances >= 0 (except treasury which can be negative)
    3. Idempotency: same idem_key produces same result, no duplicate transfers

See agentmarket-build-spec.md §2.2 and §6.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from agentmarket.core.models import Account, AccountKind, LedgerEntry


class LedgerError(Exception):
    """Base ledger error."""

    pass


class InsufficientFundsError(LedgerError):
    """Insufficient funds for transfer."""

    pass


class DuplicateIdemKeyError(LedgerError):
    """Duplicate idempotency key."""

    pass


@dataclass
class Ledger:
    """Double-entry ledger.

    Pure functions for transfers - no I/O.
    All state changes return new Ledger or raise LedgerError.
    """

    total_supply: Decimal
    accounts: dict[str, Account] = field(default_factory=dict)
    entries: list[LedgerEntry] = field(default_factory=list)
    _processed_idem_keys: set[str] = field(default_factory=set, repr=False)
    _entry_seq: int = field(default=0, repr=False)

    def __post_init__(self) -> None:
        # Initialize treasury if not present
        if "treasury" not in self.accounts:
            self.accounts["treasury"] = Account(
                id="treasury",
                kind=AccountKind.TREASURY,
                balance=self.total_supply,
            )

    def get_account(self, account_id: str) -> Account | None:
        """Get account by ID."""
        return self.accounts.get(account_id)

    def get_balance(self, account_id: str) -> Decimal:
        """Get account balance."""
        account = self.accounts.get(account_id)
        return account.balance if account else Decimal("0")

    def transfer(
        self,
        src_id: str,
        dst_id: str,
        amount: Decimal,
        reason: str,
        ts: datetime,
        ref_task: str | None = None,
        idem_key: str | None = None,
    ) -> Ledger:
        """Execute a transfer between accounts.

        Returns a new Ledger with the transfer applied.
        Raises LedgerError on invariant violation.
        """
        if idem_key is not None and idem_key in self._processed_idem_keys:
            # Idempotent: already processed
            return self

        # Validate
        if amount <= 0:
            raise LedgerError(f"Transfer amount must be positive: {amount}")
        if src_id == dst_id:
            raise LedgerError(f"Cannot transfer to same account: {src_id}")

        # Get or create accounts
        src = self._get_or_create(src_id)
        dst = self._get_or_create(dst_id)

        # Check funds (treasury can go negative for grants)
        if src.kind != AccountKind.TREASURY and src.balance < amount:
            raise InsufficientFundsError(
                f"Insufficient funds in {src_id}: {src.balance} < {amount}"
            )

        # Create entry
        self._entry_seq += 1
        entry = LedgerEntry(
            id=self._entry_seq,
            ts=ts,
            src=src_id,
            dst=dst_id,
            amount=amount,
            reason=reason,
            ref_task=ref_task,
            idem_key=idem_key or f"{self._entry_seq}_{ts.timestamp()}",
        )

        # Apply transfer
        new_accounts = dict(self.accounts)
        new_accounts[src_id] = Account(
            id=src.id,
            kind=src.kind,
            balance=src.balance - amount,
        )
        new_accounts[dst_id] = Account(
            id=dst.id,
            kind=dst.kind,
            balance=dst.balance + amount,
        )

        # Track idempotency
        new_idem_keys = set(self._processed_idem_keys)
        if idem_key:
            new_idem_keys.add(idem_key)

        # Create new ledger
        new_ledger = Ledger(
            total_supply=self.total_supply,
            accounts=new_accounts,
            entries=[*self.entries, entry],
            _processed_idem_keys=new_idem_keys,
            _entry_seq=self._entry_seq,
        )

        # Verify conservation invariant
        if not new_ledger._check_conservation():
            raise LedgerError("Conservation invariant violated after transfer")

        return new_ledger

    def create_escrow(
        self,
        task_id: str,
        poster_id: str,
        amount: Decimal,
        ts: datetime,
        idem_key: str | None = None,
    ) -> Ledger:
        """Create an escrow for a task.

        Moves funds from poster to escrow:task_id.
        """
        escrow_id = f"escrow:{task_id}"
        return self.transfer(
            src_id=poster_id,
            dst_id=escrow_id,
            amount=amount,
            reason="escrow_lock",
            ts=ts,
            ref_task=task_id,
            idem_key=idem_key or f"escrow_create_{task_id}",
        )

    def release_escrow(
        self,
        task_id: str,
        agent_id: str,
        pay_amount: Decimal,
        refund_amount: Decimal,
        ts: datetime,
        idem_key: str | None = None,
        poster_id: str | None = None,
    ) -> Ledger:
        """Release escrow to agent and refund remainder to poster.

        Invariants:
            - escrow_balance = pay + refund
            - escrow goes to 0 after release
        """
        escrow_id = f"escrow:{task_id}"
        escrow_balance = self.get_balance(escrow_id)

        if escrow_balance != pay_amount + refund_amount:
            raise LedgerError(
                f"Escrow release mismatch: {escrow_balance} != {pay_amount} + {refund_amount}"
            )

        # First transfer: escrow -> agent
        ledger = self.transfer(
            src_id=escrow_id,
            dst_id=agent_id,
            amount=pay_amount,
            reason="payment",
            ts=ts,
            ref_task=task_id,
            idem_key=f"{idem_key or 'release'}_pay_{task_id}"
            if idem_key
            else f"release_pay_{task_id}",
        )

        # Refund remainder to poster (falls back to treasury if unknown)
        if refund_amount > 0:
            refund_dst = poster_id or "treasury"
            ledger = ledger.transfer(
                src_id=escrow_id,
                dst_id=refund_dst,
                amount=refund_amount,
                reason="refund",
                ts=ts,
                ref_task=task_id,
                idem_key=f"{idem_key or 'release'}_refund_{task_id}"
                if idem_key
                else f"release_refund_{task_id}",
            )

        return ledger

    def stake(
        self,
        task_id: str,
        agent_id: str,
        amount: Decimal,
        ts: datetime,
        idem_key: str | None = None,
    ) -> Ledger:
        """Lock stake from agent for a task.

        Moves funds from agent to stake:task_id.
        """
        stake_id = f"stake:{task_id}"
        return self.transfer(
            src_id=agent_id,
            dst_id=stake_id,
            amount=amount,
            reason="stake_lock",
            ts=ts,
            ref_task=task_id,
            idem_key=idem_key or f"stake_{task_id}",
        )

    def slash_stake(
        self,
        task_id: str,
        ts: datetime,
        idem_key: str | None = None,
    ) -> Ledger:
        """Slash stake to treasury on task failure.

        Moves funds from stake:task_id to treasury.
        """
        stake_id = f"stake:{task_id}"
        stake_balance = self.get_balance(stake_id)

        if stake_balance <= 0:
            raise LedgerError(f"No stake to slash for task {task_id}")

        return self.transfer(
            src_id=stake_id,
            dst_id="treasury",
            amount=stake_balance,
            reason="slash",
            ts=ts,
            ref_task=task_id,
            idem_key=idem_key or f"slash_{task_id}",
        )

    def return_stake(
        self,
        task_id: str,
        agent_id: str,
        ts: datetime,
        idem_key: str | None = None,
    ) -> Ledger:
        """Return stake to agent on successful completion.

        Moves funds from stake:task_id to agent.
        """
        stake_id = f"stake:{task_id}"
        stake_balance = self.get_balance(stake_id)

        if stake_balance <= 0:
            raise LedgerError(f"No stake to return for task {task_id}")

        return self.transfer(
            src_id=stake_id,
            dst_id=agent_id,
            amount=stake_balance,
            reason="stake_return",
            ts=ts,
            ref_task=task_id,
            idem_key=idem_key or f"stake_return_{task_id}",
        )

    def grant(
        self,
        agent_id: str,
        amount: Decimal,
        ts: datetime,
        idem_key: str | None = None,
    ) -> Ledger:
        """Grant bootstrap credits to a new agent.

        Transfers from treasury to agent.
        """
        return self.transfer(
            src_id="treasury",
            dst_id=agent_id,
            amount=amount,
            reason="grant",
            ts=ts,
            idem_key=idem_key or f"grant_{agent_id}_{ts.timestamp()}",
        )

    def apply_demurrage(
        self,
        agent_id: str,
        rate: Decimal,
        threshold: Decimal,
        ts: datetime,
        idem_key: str | None = None,
    ) -> tuple[Ledger, Decimal]:
        """Apply demurrage (wealth tax) to an agent.

        Only applies to balances above threshold.
        Returns (new_ledger, amount_taxed).
        """
        balance = self.get_balance(agent_id)
        if balance <= threshold:
            return self, Decimal("0")

        taxable = balance - threshold
        tax = (taxable * rate).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)

        if tax <= 0:
            return self, Decimal("0")

        new_ledger = self.transfer(
            src_id=agent_id,
            dst_id="treasury",
            amount=tax,
            reason="demurrage",
            ts=ts,
            idem_key=idem_key or f"demurrage_{agent_id}_{ts.timestamp()}",
        )

        return new_ledger, tax

    def _get_or_create(self, account_id: str) -> Account:
        """Get existing account or create new agent account."""
        if account_id in self.accounts:
            return self.accounts[account_id]

        # Determine kind from prefix
        kind = AccountKind.AGENT
        if account_id.startswith("escrow:"):
            kind = AccountKind.ESCROW
        elif account_id.startswith("stake:"):
            kind = AccountKind.STAKE
        elif account_id == "treasury":
            kind = AccountKind.TREASURY

        return Account(id=account_id, kind=kind, balance=Decimal("0"))

    def _check_conservation(self) -> bool:
        """Verify conservation invariant: sum of balances = total supply."""
        total = sum(acc.balance for acc in self.accounts.values())
        return total == self.total_supply

    def get_escrow_balance(self, task_id: str) -> Decimal:
        """Get escrow balance for a task."""
        return self.get_balance(f"escrow:{task_id}")

    def get_stake_balance(self, task_id: str) -> Decimal:
        """Get stake balance for a task."""
        return self.get_balance(f"stake:{task_id}")

    def summary(self) -> dict[str, Decimal]:
        """Get ledger summary by account kind."""
        summary: dict[str, Decimal] = defaultdict(Decimal)
        for acc in self.accounts.values():
            summary[acc.kind.value] += acc.balance
        return dict(summary)
