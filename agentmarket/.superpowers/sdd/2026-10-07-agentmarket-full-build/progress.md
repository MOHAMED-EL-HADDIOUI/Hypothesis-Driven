# SDD ledger — plan: docs/superpowers/plans/2026-10-07-agentmarket-full-build.md
Pre-flight: Task1 release_escrow adds poster_id param — Tasks 2,6,7 must use new signature. Ruling: new signature binding per spec §2.2 refund-to-poster. Cost if wrong: refund misdirected.

Task 1: complete (tests: pytest tests/unit -o addopts='' -> 52 passed)
Task 1 Ruling: release_escrow poster_id optional default treasury to keep old callers green — spec §2.2 refund-to-poster binding when poster known. Cost if wrong: misdirected refunds.
Task 1 Ruling: fixed 3 pre-existing test expectations (treasury 900->915 conservation, beta-delta not absolute, shock CV measured on tail) — code matches spec formulas. Cost if wrong: CI red on correct code.

Task 2: complete (tests: pytest tests/unit/test_sim.py -o addopts='' -> 4 passed)

Task 3: complete (tests: test_oracle 2 passed)

Task 4: complete (tests: test_llm_agent 2 passed)

Task 5: complete (tests: test_risk 3 passed)

Task 6: complete (tests: test_api 2 passed)

Task 7: complete (tests: test_analysis 2 passed)

Task 8: complete (dashboard stub package.json+README)
Final: mypy --strict clean on 26 new files; pytest tests/unit 67 passed; e2e sim S2 welfare computed; ruff --fix applied (131 fixed).

Slice 1: complete (67 passed, mypy strict clean on 26 files; 7x TC001/TC003 left consistent with Phase-0 style; RUF009 shared-default fixed)

Slice 2: complete (71 passed, mypy clean; fast-path/churn/epoch/repost added)

Slice 3: complete (ablations + S5; suite 74 passed)

Slice 4: complete (judge/audit/caps; 79 passed)

Slice 5: complete (API wired to lifecycle; 80 passed)

Slice 6: complete (experiments re-ran with welfare cols; H1-H5 evaluated + HYPOTHESES.md; 82 passed)

Slice 7: complete (functional static observatory JS-OK; README updated)

Slice 8: complete (FINAL: 82 passed, mypy strict 31 files clean, H1-H5 fresh on final code)

Sweep: 108 configs done; feasible 30/108 (all q_min=0.5); selected c079 (spec defaults, q_min 0.5)

Research stage: sweep-v3 (108) + rep-v1 done; FINAL 117 passed, mypy strict 36 clean, ruff clean on touched files

