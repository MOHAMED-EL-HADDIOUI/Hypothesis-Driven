# Hypothesis status (simulation evidence; live evidence pending)

**Simulation-supported ≠ fully empirically established.** No hypothesis below
counts as empirically proven until the live benchmarks execute.

| Hypothesis | Simulation status | Live evidence required |
| ---------- | ----------------- | ---------------------- |
| H1 | SUPPORTED | live confirmation on original-v1 + replication-v1 |
| H2 | SUPPORTED | live confirmation (price dynamics under real costs) |
| H3 | SUPPORTED (bounded) | verify q_min boundary under real LLM economics (0.5 vs 0.6/0.7 arms) |
| H4 | SUPPORTED | live confirmation (bid shading with real stakes) |
| H5 | PARTIALLY SUPPORTED | live adversarial evaluation per H5_LIVE_PROTOCOL.md |

Upgrade rules: H1–H4 → SUPPORTED only after live CIs exclude the null on BOTH
benchmarks; H5 → SUPPORTED only after the H5 matrix success criteria are met
on both benchmarks (see H5_LIVE_PROTOCOL.md). Any live failure is reported,
never re-tuned away (thresholds frozen in PROTOCOL_FREEZE.md).

## H3 live boundary design (frozen threshold set — do not optimize post-hoc)

- Primary comparison: selected candidate (q_min=0.5) S1 cost/success vs B1.
- Secondary boundary arms: q_min ∈ {0.6, 0.7} on the SAME S1 tasks
  (analysis-only re-scoring of live outputs; $0 marginal cost).
- Decision rule: H3 holds iff at q_min=0.5, M cps ≤ 2× B1 cps with 95% CI,
  AND the 0.6/0.7 arms reproduce the sim boundary direction (M worse).
  If the boundary does NOT reproduce, H3 → INCONCLUSIVE (reported, not tuned).
