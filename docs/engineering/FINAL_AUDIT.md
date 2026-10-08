# Final audit (second pass, 2026-10-07)

Method: re-ran every gate + targeted re-verification per finding below.
Security pattern scan (eval/exec/system/shell/pickle/unsafe-yaml): zero hits.
Secret-adjacent logging scan: zero hits.

## Software engineering

| Finding | Was | Status | Evidence | Files / tests | Remaining limitation |
|---|---|---|---|---|---|
| A1 no auth | Critical | FIXED | 8 auth tests: 401/403 matrix, spoof, escalation, expiry, revocation, MCP, WS-4401 | `security/`, `test_auth.py`, `test_dbkeys.py` | TLS termination is a deploy concern |
| A2 memory-only state | Critical | FIXED | SQLite round-trip + restart-rebuild API test; cross-process killproof; conservation after reload | `store/`, `test_persistence_api.py`, `test_kill_replay.py` | Multi-worker needs Postgres (compose ready, not load-tested) |
| A3 no observability | High | FIXED | JSON logs + secret scrub, 14 metrics + histograms, OTel spans, `/metrics`, request IDs | `obs.py`, `test_observability.py` | No centralized log shipper configured |
| A4 no rate limits | High | FIXED | Token bucket on mutations/WS/MCP + Redis variant, 1MB body cap, 429/413 tests | `security/ratelimit.py`, `test_abuse.py` | Per-IP firewalling is deploy-level |
| A5 injection | High | FIXED | Structured prompts, blinding + fail-closed leakage, 5 adversarial content tests | `test_abuse.py`, `blinding.py` | No runtime output firewall; documented |
| A6 per-call loops | Medium | FIXED | Shared `httpx.AsyncClient`, `arun_pipeline`, lifespan open/close, leak test | `experiments/http.py`, `test_async_lifecycle.py` | CLI still uses one loop per run (fine) |
| A7 MCP spoofing | Medium | FIXED | Principal-bound tools, self-or-role checks, spoof tests | `mcp_server.py`, `test_auth.py` | — |
| A8 docker hygiene | Medium | FIXED | Non-root user, healthcheck, no `--reload`, resource limits | `Dockerfile`, `compose` | Image build not executed here (no daemon); stated, not claimed |
| A9 weak e2e | Medium | PARTIALLY FIXED | 12-scenario authed E2E + httpx-level fault matrix through real orchestration | `test_full_lifecycle.py`, `test_fault_injection.py` | No standalone stub-server process |
| A10 duplication | Low | FIXED | Single derived tier-skill source; sim vs live agents documented as separate roles | `live_run.py` | — |

## AI engineering

| Finding | Was | Status | Evidence | Files / tests | Remaining limitation |
|---|---|---|---|---|---|
| B1 no calibrated judge | Critical | PARTIALLY FIXED | Tier-1 real; calibration interface + kappa + honest NOT CLAIMED status; fixture-only tier-2 | `calibration.py`, `test_calibration.py` | No human-labelled dataset: the actual blocker |
| B2 prompt eval | High | FIXED | Registry (hash/owner/changelog/history) + `eval prompts` harness + frozen-template proof | `prompts.py`, `eval_harness.py`, `test_prompts_eval.py` | Measures structure, not quality (stated) |
| B3 estimate-only cost | High | FIXED | Actuals from provider usage, unknown→cap, per-task reconciliation report | `reconcile.py`, `test_prompts_eval.py` | Reconciliation needs live data to exercise |
| B4 no monitoring | High | PARTIALLY FIXED | Latency/cost/judge/disagreement metrics emitted per call | `obs.py`, adapters booking | No drift-analysis job yet |
| B5 context overflow | Medium | PARTIALLY FIXED | Classified, non-retryable, fail-fast with stake slash (never silent) | `test_fault_injection.py` | No chunking/split strategy |
| B6 bias/harm eval | Medium | NOT FIXED | Out of scope pre-pilot; documented in STATUS.md | — | Required before any robustness publication |
| B7 fine-tuning | Low | NOT APPLICABLE | Correctly absent; no hook needed yet | — | — |

## UI

| Finding | Was | Status | Evidence | Files / tests | Remaining limitation |
|---|---|---|---|---|---|
| C1 static stub | High | FIXED | 6 views (overview/tape/prices/agents/experiments/replay), static-by-architecture (no Next.js anywhere in repo spec) | `dashboard/`, `test_dashboard.py` | No browser-driven test run |
| C2 a11y | Medium | FIXED | Tabs pattern, skip link, live regions, labels, focus, contrast-safe palette, reduced motion | `test_dashboard.py` | No screen-reader run |
| C3 states | Medium | FIXED | Loading/empty/error/disconnected/reconnecting + backoff + dedupe + ordering | `app.js`, structure tests | — |
| C4 responsive | Low | FIXED | Breakpoints at 720px, density preserved | CSS + token test | No device-lab run |
| C5 onboarding | Low | FIXED | Glossary covering all 10 concepts | `index.html` | — |
| C6 tokens | Low | FIXED | Single `:root` block incl. light theme; no hardcoded values outside it | token test | — |

## Cross-cutting verification (this pass)

- Tests: 249 passed (`pytest tests`), incl. property + integration + e2e.
- `ruff check` clean, `ruff format --check` clean (repo-wide, committed separately).
- `mypy --strict` clean (94 files). Measured: 11.6ms/req post-task, 16ms replay.
- Migrations 0001–0003 upgrade/downgrade/upgrade green (real alembic, SQLite).
- Security scans above: clean. Secrets: env-only + redaction tested.
