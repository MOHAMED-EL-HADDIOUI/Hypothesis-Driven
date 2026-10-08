"""Stable application error taxonomy (mapped to HTTP responses)."""


class AppError(Exception):
    """Base error with a client-safe message and HTTP status."""

    status_code: int = 500
    code: str = "internal"


class AuthenticationError(AppError):
    """Missing or invalid credentials."""

    status_code = 401
    code = "unauthenticated"


class AuthorizationError(AppError):
    """Valid identity, insufficient permission (includes ID spoofing)."""

    status_code = 403
    code = "forbidden"


class ValidationError(AppError):
    """Malformed request or schema violation."""

    status_code = 422
    code = "invalid"


class RateLimitError(AppError):
    """Quota exceeded; client should back off."""

    status_code = 429
    code = "rate_limited"


class BudgetExceededError(AppError):
    """Spend cap reached (distinct from experiments BudgetExceededError)."""

    status_code = 402
    code = "budget_exceeded"


class ProviderError(AppError):
    """Upstream provider failure (normalized)."""

    status_code = 502
    code = "provider_error"


class JudgeError(AppError):
    """Evaluation failure."""

    status_code = 502
    code = "judge_error"


class PersistenceError(AppError):
    """Durable store failure."""

    status_code = 503
    code = "persistence_error"


class ReplayError(AppError):
    """Corrupt or inconsistent event stream."""

    status_code = 500
    code = "replay_error"


class ConflictError(AppError):
    """State conflict (duplicate, stale, or superseded mutation)."""

    status_code = 409
    code = "conflict"


class NotFoundError(AppError):
    """Unknown task, agent, run, or artifact."""

    status_code = 404
    code = "not_found"
