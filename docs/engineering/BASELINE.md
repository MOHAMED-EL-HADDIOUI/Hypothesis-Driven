# Engineering baseline (commit `d375dab`, 2026-10-07)

Commands run from repo root (`C:\Users\asus\OneDrive\Desktop\hypothesis-driven`):

```text
python -m pytest tests -o addopts="" -q   → 193 passed, 1 warning
python -m ruff check src tests            → All checks passed!
python -m mypy src                        → Success: no issues found in 76 source files
```

## Runtime architecture

- `api/` FastAPI routes + MCP + WS, all backed by an in-process
  `MarketLifecycle` singleton (`api/state.py`). No DB/Redis calls in `src/`.
- Mechanism core (`market/`, `ledger/`, `reputation/`) is pure functions.
- `sim/`, `oracle/`, `agents/`, `risk/`, `analysis/` are libraries.
- `experiments/` hosts CLIs (live_run, sweep, replicate, phase2_check, rehearsal).

## Key modules / dependency direction

`core` ← `ledger`, `market`, `reputation` ← `sim`, `oracle`, `agents` ←
`experiments`, `api`. No cycles. `analysis` is sink-only.

## Persistence model

- Postgres 16 + Redis 7 exist in docker-compose and CI services only.
- Zero references to asyncpg/sqlalchemy/redis in `src/` (verified by grep).
- All state (ledger, reputation, events, tasks, awards) is process memory.
- One alembic migration exists (`migrations/versions/20261007_0001_initial_schema.py`).

## Authentication model

None. No tokens, roles, or identity binding on HTTP/WS/MCP.

## API surfaces

REST `/v1/*` (agents, tasks, bids, results, prices, ledger, stream WS),
MCP tools (`list_open_tasks`, `submit_bid`, ...), `MarketView` polling.
No versioning beyond `/v1`, no pagination, no rate limits.

## Provider/judge architecture

`ProviderAdapter` protocol + `FakeAdapter`; OpenAI/Anthropic REST adapters
with injected transports; blinded `JudgeInput`; tier-1 verifiers real,
tier-2/3 fixture-backed (NOT calibrated — no human dataset exists).

## Observability state

Zero logging calls, zero metrics, zero traces in `src/`. Deps available:
structlog, prometheus_client, opentelemetry-sdk.

## UI architecture

Static `dashboard/index.html + app.js` (no framework, no build, no tests).

## Test inventory (193 total)

unit ~178 (incl. gates/acceptance/network-proof), e2e (TestClient flow),
property (auction/ledger invariants), replay. No fault-injection against a
real HTTP stub, no WS/auth/security tests, no persistence tests.

## Known limitations (pre-fix)

A1 no auth · A2 memory-only state · A3 no observability · A4 no rate limits ·
A5 no injection defenses · A6 per-call event loops · B1 no calibrated judge ·
B2 no prompt eval harness · B3 estimate-only accounting · C1 static dashboard.
