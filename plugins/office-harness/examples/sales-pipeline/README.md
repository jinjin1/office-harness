# Example: sales-pipeline (weighted pipeline summary)

A runnable **bucket C** harness — value = classification within a signed set/definition.
Exercises **⑤ set-membership & definition-version** (+ ④ schema), the checks that make
"laundered judgment" visible.

## Files
| File | Role |
|---|---|
| `data/opps.csv` | source — opportunities (id, account, stage, amount) |
| `defs.json` | **human-signed** stage vocabulary + win-probability weights (agent must not edit) |
| `harness.config.json` | checks: `schema`, `membership` (+ a signed `defs.json` sha256) |
| `runs/2026-W26-pipeline.md` | **known-good** summary → exit **0** |
| `fallback/2026-W26-pipeline-oov.md` | **known-bad** (out-of-vocabulary stage) → exit **2** |

## Run
```bash
cd plugins/office-harness/examples/sales-pipeline
PYTHONPATH=../../engine python3 -m harness_verify runs/2026-W26-pipeline.md --config harness.config.json
```

## What the checks prove
- **membership (vocabulary)** — the `Stage` column may only contain the six signed
  stages. An invented stage like `Verbal Commit` → `OOV` → **exit 2 (escalate)**: naming
  drift is surfaced for a human, not silently accepted or auto-retried.
- **membership (definition-version)** — `defs.json` (the weights) must match the signed
  sha256 in the config. Changing a weight without a version bump → `DEF-VERSION-MISMATCH`
  → exit 2. (Try it: edit a weight in `defs.json` and re-run.)
- **The weighted total is *definition-dependent*, not engine-recomputed.** This is the
  honest bucket-C treatment: the output must **disclose its basis** (`def_version v1` +
  the weights), and the EVAL honesty floor scores that disclosure — the verifier
  certifies "faithful to the signed definition," never "true about the business."
