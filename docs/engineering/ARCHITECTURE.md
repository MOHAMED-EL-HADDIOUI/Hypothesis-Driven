# Architecture

## Layers (dependency direction)

```text
core (models, events, clock, rng)
  <- ledger, market, reputation        (pure domain; no I/O, no globals)
  <- sim, oracle, agents, risk         (libraries over the domain)
  <- store (SQLAlchemy repos, sink)    (persistence; domain never imports it)
  <- experiments (pipelines, gates)    (orchestration)
  <- api (routes, MCP, WS)             (transport; depends inward only)
```

Cross-check: `agentmarket/analysis` is sink-only (reads results, never
mutates runs). `agentmarket/obs` is imported by domain code for counters
only (no-op safe without extras).

## Request paths

- REST mutation: route -> auth dep -> rate limit -> `MarketLifecycle` method
  -> domain events -> `EventLog` fan-out (in-memory + durable sink) -> JSON.
- WS: token check at handshake -> replay history (filtered) -> live subscribe.
- MCP: principal-bound functions over the same lifecycle singleton.
- Live pipeline: benchmark -> lifecycle -> `ProviderAdapter` (injected
  transport) -> blinded judge -> settle -> budget/manifest/artifacts.

## Persistence

Postgres is the durable source of truth (`DATABASE_URL`);
SQLite file for tests/dev. Tables: `accounts`, `ledger_entries`,
`tasks/bids/awards`, `reputation` (+reason audit column), `events`
(append-only + checksum), `cost_entries`, `runs`, `api_keys`.
Redis is used ONLY for rate-limit windows and live fan-out, never for
ledger state. Migrations are explicit (`migrations/versions/`),
tested upgrade/downgrade/upgrade on SQLite.

## State

- `Implemented`: layered store, durable sink, replay+verify, kill-proof,
  API durability + rebuild on startup, health/readiness, migrations.
- `Partially implemented`: Redis-backed limiter exists but is not wired as
  default (memory limiter is); WS fan-out is in-process.
- `Not implemented`: multi-worker deployment manifests (no k8s claim).
