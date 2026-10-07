# Phase-2 GO / NO-GO

## Proven (simulation evidence)

- H1 SUPPORTED: +35.1%, CI excludes 0, replicates on independent pool.
- H2 SUPPORTED: shock adaptivity. H4 SUPPORTED: truthful near-optimal (0.08%).
- H3 SUPPORTED (bounded): holds at q_min=0.5 candidate; fails ≥0.6 (boundary mapped).
- H5 PARTIALLY SUPPORTED: reputation decay in sim; live adversaries pending.
- Sweep: 108 configs, feasible 30/108, selected c079 (spec defaults + q_min 0.5).

## Implemented (ready, $0 spent, 0 provider calls)

- Provider boundary (`ProviderAdapter` + normalized `LLMResponse`), 8 fake modes.
- Modes fixture/mock/dry-run (zero network) + live refusal gate.
- Budget guard (per-request/run/global, estimate gate, audit trail) + kill switch.
- Fixture pipeline = live orchestration (benchmark→…→manifest); equivalence tested.
- Blinded judge + audit records; deterministic pricing (fail-closed); auto manifests.
- Benchmark gates (original-v1 + rep-v1 checksummed); live original/replication
  commands exist but refuse without full config.

## Candidate (evidence-backed, NOT frozen)

- `q_min=0.5`, sweep-selected weights/q_target, H1–H4 sim verdicts.

## External decision required

Provider, per-tier models, tier mapping, USD budget + caps, protocol freeze
(incl. q_min ratification), license/publication, blog vs paper.

## Blocking conditions

Any of: provider/models/pricing/budget/benchmark/protocol-version unresolved;
`dry_run` on; `confirm_live_spend` absent; benchmark checksum mismatch;
unknown pricing; budget exhausted.

## Go criteria

- [ ] All items above under "External decision required" signed off
- [ ] `phase2_check` technical checks all ok AND blockers cleared by sign-off
- [ ] First run is replication-v1 dry-run, then 5-task live pilot with caps
- [ ] Manifest + audit reviewed before scaling to full benchmark

**FIRST LIVE RUN ALLOWED ONLY WHEN ALL GO CRITERIA ARE SATISFIED.**
