# harness_verify — the verifier engine

Stdlib-only Python. Driven by a declarative `harness.config.json` so non-coders
never ship bespoke Python per task. Deterministic: local snapshots only, no
network / clock / randomness.

```bash
python3 -m harness_verify <output.md> --config harness.config.json [--now YYYY-MM-DD] [--json]
# exit: 0 clean · 1 fixable (loop retries) · 2 escalate (human needed)
```

Full config + check reference: [`../../../docs/ENGINE.md`](../../../docs/ENGINE.md).

## Layout
```
harness_verify/
  engine.py        orchestrator + CLI + exit aggregation
  formula.py       safe arithmetic evaluator (no calls/attributes)
  sources.py       snapshot loading + markdown table/number parsing
  checks/
    base.py        Finding / severity / exit-code discipline
    numeric.py     ① recompute + direction screen
    citation.py    ② citation-span traceability
    coverage.py    ③ coverage gate (declarative filter)
    schema.py      ④ schema/format guard
    membership.py  ⑤ set-membership & definition-version
    freshness.py   ⑥ freshness & join-integrity
harness_control/   control plane (Phase 2) — vendored alongside harness_verify
  runrecord.py     runs/<id>.json schema + typed verdict (compute_verdict)
  panel.py         panel-of-N aggregation (median, spread, gate)
  checkpoint.py    HITL checkpoint status (agent may write request, never signoff)
  dashboard.py     runs/*.json → self-contained dashboard.html (verdict-driven)
  learn.py         K≥3 run-mining → guarded-rule candidates
  schedule.py      as_of-window skip for scheduled (cron) runs
tests/             test_engine.py (verifier) + test_control.py (control) — 77 tests
```

## Tests
```bash
PYTHONPATH=. python3 -m unittest discover -s tests -v   # runs both test files
```

## Run the control-plane CLIs
```bash
PYTHONPATH=. python3 -m harness_control.dashboard <runs_dir> -o dashboard.html
PYTHONPATH=. python3 -m harness_control.learn <runs_dir> --k 3
```
