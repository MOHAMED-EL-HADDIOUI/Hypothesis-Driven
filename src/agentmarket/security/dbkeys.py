"""Database-backed API key store (survives restarts, unlike memory keys)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from agentmarket.security.auth import ROLES, ApiKeyRecord, KeyStore, Principal, hash_key, mint_key
from agentmarket.store.db import Database
from agentmarket.store.models import ApiKeyRow


def _to_record(row: ApiKeyRow) -> ApiKeyRecord:
    raw_roles: list[str] = row.roles if isinstance(row.roles, list) else []
    roles: list[str] = list(raw_roles)
    expires = row.expires_at
    if expires is not None and not isinstance(expires, str):
        expires = expires.isoformat()
    return ApiKeyRecord(
        key_id=row.id,
        key_hash=row.key_hash,
        roles=list(roles),
        agent_id=row.agent_id,
        revoked=bool(row.revoked),
        expires_at=expires,
    )


class DbKeyStore(KeyStore):
    """Persistent key registry with the same semantics as KeyStore."""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._keys: dict[str, ApiKeyRecord] = {}  # unused: all state lives in the database

    async def acreate(
        self, roles: list[str], agent_id: str | None = None, ttl_days: int | None = None
    ) -> tuple[str, str]:
        """Mint a key; returns (key_id, raw). Only the hash is stored."""
        unknown = [r for r in roles if r not in ROLES]
        if unknown:
            raise ValueError(f"unknown roles: {unknown}")
        if "agent" in roles and not agent_id:
            raise ValueError("agent role requires agent_id binding")
        key_id, raw = mint_key()
        expires_at = None
        if ttl_days is not None:
            expires_at = datetime.now(UTC) + timedelta(days=ttl_days)
        async with self._db.session() as session:
            session.add(
                ApiKeyRow(
                    id=key_id,
                    key_hash=hash_key(raw),
                    roles=list(roles),
                    agent_id=agent_id,
                    revoked=False,
                    expires_at=expires_at,
                )
            )
        return key_id, raw

    async def averify(self, raw: str | None) -> Principal | None:
        """Authenticate a presented key (None on any failure, no oracle)."""
        if not raw:
            return None
        async with self._db.session() as session:
            rows = await session.execute(
                select(ApiKeyRow).where(ApiKeyRow.key_hash == hash_key(raw.strip()))
            )
            row = rows.scalars().first()
            rec = _to_record(row) if row is not None else None
        if rec is None or rec.revoked or rec.expired():
            return None
        return Principal(key_id=rec.key_id, roles=frozenset(rec.roles), agent_id=rec.agent_id)

    async def arevoke(self, key_id: str) -> bool:
        """Revoke by key ID."""
        async with self._db.session() as session:
            row = await session.get(ApiKeyRow, key_id)
            if row is None:
                return False
            row.revoked = True
            return True
