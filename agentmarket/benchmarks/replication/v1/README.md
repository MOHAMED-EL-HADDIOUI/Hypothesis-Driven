# Replication benchmark v1 (rep-v1)

Second independent task set per protocol §10.1 ("run all conditions on a
second, independently generated task set").

## Independence methodology

1. **Separate generator**: `src/agentmarket/oracle/replication.py`
   (`generate_replication_benchmark`, seed 7). The original
   (`oracle/judge.generate_benchmark`) was not touched, renamed, or reshuffled.
2. **Disjoint ID namespace**: `rep-<skill>-<nn>` vs `b<tid>`. Verified by
   `test_no_overlap_with_original` (zero ID intersection).
3. **Disjoint content families**: original uses bare integer-pair rows,
   `ent-N` names, `t1/t2` tests, `summary-N` strings. Replication uses HR
   (employees/departments) and sales (orders/products) SQL, invoice/email
   extraction with vendor/amount/date fields, review/meeting summarization
   with key-point golds, and palindrome/fizzbuzz/reverse-words katas.
   Zero payload intersection (same test).
4. **Same experimental dimensions**: 4 skills x 50, difficulty 20 easy /
   20 medium / 10 hard per skill, 20% hidden holdout (10 per skill).
   Difficulty assigned by construction order, hidden flags from an
   independent RNG stream.
5. **Versioned + checksummed**: `VERSION`, `checksums.sha256`. This directory
   is frozen; any v2 goes in a new directory.

## Simulation mapping

`rep_to_sim_tasks()` maps replication tasks to simulator dicts preserving
skill/difficulty/value. Simulator outcomes depend only on those dimensions
plus seeds, so the replication comparison below tests generalizability of
the H1 effect across task draws under identical protocol.

## Results (simulation)

See `experiments/results/replication-v1/REPLICATION.md`.
