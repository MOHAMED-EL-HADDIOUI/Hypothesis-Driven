# First Live Run Runbook (operator sequence)

The repository currently stops at **step 10**. Steps 11+ require human
approvals that do not exist yet. Do not proceed past step 10.

1. Review scientific sign-off (`experiments/PROTOCOL_FREEZE.md`, candidate status).
2. Review provider/model sign-off (`PHASE2_SIGNOFF.md` §C–E, catalog sources).
3. Review budget sign-off (§G: $25/run, $70 total proposed).
4. Review publication/license decision (§J).
5. Validate approval manifest: `phase2_approval.yaml` must be fully APPROVED
   (today: PENDING — stop here if not).
6. Run `python -m agentmarket.experiments.phase2_check` — require
   `live_execution_allowed: true` (today: false).
7. Inspect `python -m agentmarket.experiments.budget_estimate --matrix B`.
8. Execute fixture regression: `live_run --mode fixture --tasks 10`.
9. Execute dry-run: `live_run --mode dry-run --tasks 10`.
10. Run live preflight and confirm DENIED-or-ALLOWED matches expectations.
    **STOP HERE in the current state (preflight denies: no approvals).**
11. Execute 10-task pilot (frozen `pilot-manifest.json`, per-run cap $2).
12. Inspect `pilot_report` output against acceptance criteria (§8 of sign-off):
    connectivity, accounting match ≤5%, manifest valid, no guard trips.
13. Decide whether main original-v1 is allowed (requires pilot acceptance pass;
    approval alone never authorizes the 200-task benchmark).
