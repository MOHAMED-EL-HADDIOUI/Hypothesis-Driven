# Final pre-live checklist (execute immediately before the first real run)

Legend: [H] human decision · [A] automated check (command in brackets).

- [ ] [H] provider selected
- [ ] [H] models selected
- [ ] [H] tier mapping approved
- [ ] [H] pricing verified (re-check list prices; update `pricing.version`)
- [ ] [H] budget approved (`phase2_approval.yaml`: provider/models/tier/budget)
- [ ] [H] q_min=0.5 approved (`protocol` field; flips SCIENTIFIC_PENDING)
- [ ] [H] protocol frozen (only via approval manifest, never by editing docs)
- [ ] [H] publication/license decision recorded
- [ ] [A] benchmark checksums verified (`benchmark_gate` / preflight)
- [ ] [A] prompt versions frozen (`oracle/prompts.py` in manifest)
- [ ] [A] judge configuration frozen (separation check passes)
- [ ] [H] credentials configured securely (env only; preflight shows PRESENT)
- [ ] [A] live preflight passes (`preflight(strict=True)`)
- [ ] [A] pilot authorized (`authorize_scope` → `pilot`)
- [ ] [A] pilot completed (10 tasks, manifest + records)
- [ ] [A] pilot accepted (`pilot-acceptance.json` pass=true)
- [ ] [A] main benchmark authorized (only after acceptance)

Steps 1–8 are human; 9–17 verify automatically. The runner enforces the order:
later steps raise until earlier ones are satisfied.
