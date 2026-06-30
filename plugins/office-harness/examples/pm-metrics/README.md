# Example: pm-metrics (weekly metrics review)

A complete, runnable reference harness — **bucket A** (the value half is numbers
recomputable from a CSV snapshot). Read it alongside the skills to see the shape
of every artifact `/harness-init → /harness-goal → /harness-verify → /harness-eval
→ /harness-run` produces.

## Files
| File | Role |
|---|---|
| `GOAL.md` | the contract (end state, machine-checkable region, two gates) |
| `harness.config.json` | declarative verifier config (checks: `schema`, `numeric_recompute`) |
| `EVAL.md` | judgment rubric (anchored to the fixtures below) |
| `CLAUDE.md` | project rules + run-mined learned rules |
| `data/metrics.csv` | the source of truth (4 weeks W23–W26) |
| `runs/2026-W26.md` | a **known-good** output → verifier exits **0** |
| `runs/2026-W25.md` | prior week (the rubric's 2-point anchor) |
| `fallback/2026-W26-buggy.md` | **known-bad**: DAU WoW (+12% vs +4.7%), conversion value, NPS sign flip → exit **1** |
| `fallback/2026-W26-weak.md` | vague, no table → unverifiable → exit **2** (the rubric's 1-point anchor) |

## Run the verifier

In this repo (engine is one directory up):
```bash
cd plugins/office-harness/examples/pm-metrics
PYTHONPATH=../../engine python3 -m harness_verify runs/2026-W26.md --config harness.config.json
```

In your own harness after `/harness-init` (the engine is vendored as `./harness_verify/`):
```bash
python3 -m harness_verify runs/2026-W26.md --config harness.config.json
```

## Bidirectional meta-verification (the verifier is tested too)
```
known-good  runs/2026-W26.md          → exit 0  ✅
known-bad   fallback/2026-W26-buggy.md → exit 1  (numbers wrong + NPS direction conflict)
weak        fallback/2026-W26-weak.md  → exit 2  (no Verification Table → unverifiable)
```
The buggy fixture is where the harness earns its keep: a live model that happens
to write correct numbers won't show the hallucination — this fixture reproduces
it so the gate's teeth are visible.

## Control plane (Phase 2)

`runs/2026-W23..W26.json` are sample run records (W26 is `AWAITING_HUMAN` — a
detractor surge of +26% triggered a checkpoint). Regenerate the dashboard and
mine recurring mistakes:

```bash
PYTHONPATH=../../engine python3 -m harness_control.dashboard runs/ -o dashboard.html --title "pm-metrics"
PYTHONPATH=../../engine python3 -m harness_control.learn runs/ --k 3
```

The dashboard renders 3 CONVERGED (green) + 1 AWAITING_HUMAN (in the human queue,
never green). Run-mining finds the NPS unit mistake (K4 → already guarded by
`numeric_recompute`) and a recurring weak `causality` axis (K3 → memory-only,
flagged for a code-guard backfill) — the kind of rules `/harness-learn` promotes
to `CLAUDE.md`.
