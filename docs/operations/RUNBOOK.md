# Operations RUNBOOK

## Local setup

```bash
pip install -e ".[dev]"
pytest tests/unit -o addopts=""
ruff check src tests && mypy src
```

## Staging / services

```bash
docker compose up -d postgres redis
alembic upgrade head
AGENTMARKET_ALLOW_ANONYMOUS=1 uvicorn agentmarket.api.main:build_app --factory  # dev only
```

Production serve uses `build_app()` (auth enforced; empty store = locked).
Provision the first key: `agentmarket keys create --role admin [--db URL]`.

## Health verification

- `GET /healthz` → liveness (no deps).
- `GET /readyz` → readiness (DB probe when durable).
- `GET /metrics` → Prometheus exposition.

## Investigating failed auctions

1. `agentmarket replay --run <RUN_ID> --db <URL>` — rebuild + conservation check.
2. Inspect `auction_cleared` event (winner/pay/seed/bids snapshot).
3. Check reputation UCBs: `GET /v1/agents/{id}`.

## Provider failures

- `llm_call` events carry attempt/error/tokens/cost per task.
- Retryable (timeout/rate_limit/transient): retried ≤ max_retries, each attempt
  in ledger + log. Permanent/malformed/context: fail fast, stake slashed.
- Judge LLM failure → score 0.0 via missing-response path (never pay for nothing).

## Judge disagreement

Tier-3 audit sample (`audit_sample`), `flag_disagreement` at |Δ|>0.2,
`disagreement` metric, re-judge with independent judge; calibration status:
`oracle.calibration.status()` (NOT CLAIMED without human labels).

## Budget incident

1. `phase2_check` shows the tripped guard; `BudgetGuard.audit_log()` lists
   every booking (estimate/actual/charged per task/kind).
2. Root-cause classes: underestimate (actual>estimate), retry storm
   (attempt counts in `llm_call` events), unknown-usage charged at cap.
3. Refill procedure: none automatic — caps are hard. New run, new budget.

## Replay procedure

```bash
agentmarket replay --run <RUN_ID> --db <DATABASE_URL>
```

Verifies checksums/order, rebuilds state, asserts conservation + consistency.

## Backup / restore

Back up the Postgres data volume; restore + `alembic upgrade head` +
`replay --run` to verify. Redis holds no durable state (safe to flush).

## Safe shutdown / rollback

SIGTERM drains uvicorn; lifespan closes HTTP pool + DB engine. Rollback =
redeploy previous image + `alembic downgrade -1` (only if the migration is
reversible — 0002/0003 are) + `replay` verification.

## Live spending (two-person rule)

1. Operator A prepares `phase2_approval.yaml` + budget; operator B reviews
   `phase2_check` output and countersigns the signoff log.
2. Pilot first (cap $2). `pilot-acceptance.json` must read pass=true.
3. Only then may the 200-task benchmark run (cap $25/run, $70 global).
