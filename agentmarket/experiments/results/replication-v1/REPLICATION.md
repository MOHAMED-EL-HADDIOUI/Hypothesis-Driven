# Replication v1 (simulation)

Original pool: generate_benchmark seed=1 + protocol difficulty mix. Replication pool: rep-v1 seed=7 (concrete disjoint instances).

## H1 effect (M vs best B2/B2b), 5 seeds, 95% bootstrap CI

- default/original: delta=885.0 CI=[885.0,885.0] pass=True
- default/replication: delta=885.0 CI=[884.9,885.1] pass=True
- selected-c079/original: delta=885.0 CI=[885.0,885.0] pass=True
- selected-c079/replication: delta=885.0 CI=[884.9,885.1] pass=True

Replication verdict: REPLICATED (relative gap 0.0%; same-direction + same order of magnitude required, not just sign).

Discrepancies: simulator outcomes depend only on (skill, difficulty, seed); concrete content differences bite only in the live phase. A sim-level match therefore confirms protocol robustness, not item generalizability — stated explicitly so the live replication keeps its meaning.
