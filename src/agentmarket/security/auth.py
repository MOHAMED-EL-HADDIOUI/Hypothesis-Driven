"""Authentication + authorization core (API keys, roles, identity binding)."""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from agentmarket.security.errors import AuthorizationError

ROLES = ("operator", "researcher", "agent", "readonly", "admin")

OPERATOR_ROUTES = frozenset({"operator", "admin"})
RESEARCH_ROUTES = frozenset({"operator", "researcher", "admin"})


@dataclass(frozen=True)
class Principal:
    """Verified caller identity (never client-asserted)."""

    key_id: str
    roles: frozenset[str] = frozenset()
    agent_id: str | None = None

    def has_role(self, *roles: str) -> bool:
        """True if the principal holds any of the roles (admin implies all)."""
        if "admin" in self.roles:
            return True
        return any(r in self.roles for r in roles)


@dataclass
class ApiKeyRecord:
    """Stored key metadata (only the hash is persisted)."""

    key_id: str
    key_hash: str
    roles: list[str] = field(default_factory=list)
    agent_id: str | None = None
    revoked: bool = False
    expires_at: str | None = None

    def expired(self, now: datetime | None = None) -> bool:
        """True when past expires_at (None means never expires)."""
        if not self.expires_at:
            return False
        stamp = now or datetime.now(UTC)
        return datetime.fromisoformat(self.expires_at) <= stamp


def hash_key(raw: str) -> str:
    """SHA-256 hash of a presented key (constant-time compare at verify)."""
    return hashlib.sha256(raw.encode()).hexdigest()


def mint_key() -> tuple[str, str]:
    """Create (key_id, raw_key). The raw key is shown ONCE at creation."""
    return f"key-{secrets.token_hex(4)}", f"amk_{secrets.token_urlsafe(32)}"


class KeyStore:
    """In-memory API key registry (DB-backed variant in dbkeys.py)."""

    def __init__(self) -> None:
        self._keys: dict[str, ApiKeyRecord] = {}

    def create(
        self, roles: list[str], agent_id: str | None = None, ttl_days: int | None = None
    ) -> tuple[str, str]:
        """Mint a key; returns (key_id, raw). Only the hash is stored."""
        unknown = [r for r in roles if r not in ROLES]
        if unknown:
            raise ValueError(f"unknown roles: {unknown}")
        if "agent" in roles and not agent_id:
            raise ValueError("agent role requires agent_id binding")
        key_id, raw = mint_key()
        expires = None
        if ttl_days is not None:
            expires = (datetime.now(UTC) + timedelta(days=ttl_days)).isoformat()
        self._keys[hash_key(raw)] = ApiKeyRecord(
            key_id=key_id,
            key_hash=hash_key(raw),
            roles=list(roles),
            agent_id=agent_id,
            expires_at=expires,
        )
        return key_id, raw

    def verify(self, raw: str | None) -> Principal | None:
        """Authenticate a presented key (None on any failure, no oracle)."""
        if not raw:
            return None
        rec = self._keys.get(hash_key(raw.strip()))
        if rec is None or rec.revoked or rec.expired():
            return None
        return Principal(key_id=rec.key_id, roles=frozenset(rec.roles), agent_id=rec.agent_id)

    def revoke(self, key_id: str) -> bool:
        """Revoke by key ID."""
        for rec in self._keys.values():
            if rec.key_id == key_id:
                rec.revoked = True
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        """Redacted export (hashes truncated, never raw keys)."""
        return {
            r.key_id: {
                "roles": r.roles,
                "agent_id": r.agent_id,
                "revoked": r.revoked,
                "hash": r.key_hash[:12] + "…",
            }
            for r in self._keys.values()
        }


def require_self_or_roles(principal: Principal, agent_id: str, *roles: str) -> None:
    """Enforce agent self-access (or an override role). Raises on violation."""
    if principal.agent_id == agent_id:
        return
    if principal.has_role(*roles):
        return
    raise AuthorizationError(f"principal {principal.key_id} may not act as agent {agent_id}")
