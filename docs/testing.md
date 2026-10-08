# Testing strategy

- **Unit** (`tests/unit`): mechanism behavior, gates, guards, adapters (mocked
  transports only at the true network boundary).
- **Property** (`tests/property`): ledger conservation/non-negativity/idempotency,
  auction invariants (Hypothesis).
- **Integration** (`tests/integration`): real alembic upgrade/downgrade/upgrade
  on SQLite; cross-process kill-and-replay on a file DB.
- **E2E** (`tests/e2e`): authenticated 12-scenario market flow via HTTP.
- **Replay** (`tests/replay`, `tests/unit/test_replay_build.py`): stream verify
  + deterministic rebuild + consistency diff.
- **Security** (`test_auth.py`, `test_abuse.py`, `test_dbkeys.py`): 401/403
  matrix, spoofing, expiry/revocation, flood/duplicate/oversize, injection.
- **Fault injection** (`test_fault_injection.py`): 8-way provider fault matrix
  through a real httpx stub (no orchestration mocks).
- **UI** (`test_dashboard.py`): required views/states/ARIA/tokens by parse.
- **Performance** (`test_performance.py`): measured smoke bounds
  (post-task ~12ms/req, replay ~16ms on reference hardware).

Run: `pytest tests -o addopts="" -q`. CI additionally runs ruff, mypy
strict, and the property/ledger jobs with fixed seeds.
