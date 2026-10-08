from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, CheckConstraint, DateTime, Float, Integer, Numeric, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Declarative base for all store tables."""


class AccountRow(Base):
    """Ledger account balance (durable mirror of domain Account)."""

    __tablename__ = "accounts"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    balance: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False, default=0)


class LedgerEntryRow(Base):
    """Double-entry record (idem_key unique => idempotent replay)."""

    __tablename__ = "ledger_entries"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_ledger_amount_pos"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    src: Mapped[str] = mapped_column(Text, nullable=False)
    dst: Mapped[str] = mapped_column(Text, nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    ref_task: Mapped[str | None] = mapped_column(Text, nullable=True)
    idem_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)


class TaskRow(Base):
    """Market task state."""

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    skill: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    budget: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    q_min: Mapped[float] = mapped_column(Float, nullable=False, default=0.7)
    state: Mapped[str] = mapped_column(Text, nullable=False, default="posted")
    poster_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    run_id: Mapped[str] = mapped_column(Text, nullable=False, default="")


class BidRow(Base):
    """Sealed bid (one row per agent per task)."""

    __tablename__ = "bids"

    task_id: Mapped[str] = mapped_column(Text, primary_key=True)
    agent_id: Mapped[str] = mapped_column(Text, primary_key=True)
    price: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    eta_s: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)


class AwardRow(Base):
    """Auction award."""

    __tablename__ = "awards"

    task_id: Mapped[str] = mapped_column(Text, primary_key=True)
    agent_id: Mapped[str] = mapped_column(Text, nullable=False)
    pay: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False)
    stake: Mapped[float] = mapped_column(Numeric(18, 6), nullable=False, default=0)


class ReputationRow(Base):
    """Beta posterior snapshot per (agent, skill) with audit trail."""

    __tablename__ = "reputation"

    agent_id: Mapped[str] = mapped_column(Text, primary_key=True)
    skill: Mapped[str] = mapped_column(Text, primary_key=True)
    alpha: Mapped[float] = mapped_column(Float, nullable=False)
    beta: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")


class StoredEvent(Base):
    """Append-only event log (the durable source of truth)."""

    __tablename__ = "events"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    aggregate_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    actor_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    ts: Mapped[str] = mapped_column(DateTime(timezone=True), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    correlation_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    causation_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    checksum: Mapped[str] = mapped_column(Text, nullable=False)


class CostEntryRow(Base):
    """Booked spend per (run, task, kind)."""

    __tablename__ = "cost_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(Text, nullable=False, index=True)
    task_id: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    estimated: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    actual: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    charged: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    idem_key: Mapped[str] = mapped_column(Text, unique=True, nullable=False)


class RunRow(Base):
    """Experiment run manifest (auto-generated, immutable after complete)."""

    __tablename__ = "runs"

    run_id: Mapped[str] = mapped_column(Text, primary_key=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class ApiKeyRow(Base):
    """API key registry (only hashes stored, never raw keys)."""

    __tablename__ = "api_keys"

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    key_hash: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    roles: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=list)
    agent_id: Mapped[str | None] = mapped_column(Text, nullable=True)
    revoked: Mapped[bool] = mapped_column(nullable=False, default=False)
    expires_at: Mapped[str | None] = mapped_column(DateTime(timezone=True), nullable=True)
