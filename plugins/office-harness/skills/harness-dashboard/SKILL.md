---
name: harness-dashboard
description: "Generate or refresh an office-harness control dashboard (dashboard.html) from the harness's runs/*.json records. Renders a verdict-driven view — CONVERGED is the only green; CAPPED/ESCALATE/AWAITING_HUMAN show amber/red/purple with reasons — plus provenance badges, per-source freshness, budget burn, a human-checkpoint queue, and an eval-total trend. Use to see the state of a running harness or after /harness-run. Triggers: \"/harness-dashboard\", \"show the harness dashboard\", \"대시보드 만들어\", \"관제 화면\", \"refresh the dashboard\"."
---

# /harness-dashboard — the control surface

Storage and presentation are separated: the dashboard reads **only `runs/*.json`** (the records `/harness-run` writes). **Color is driven by the typed verdict, never by `verifier_exit`** — so a run that passes the deterministic gate but stalls the judgment gate, hits a budget cap, or awaits a human is visibly *not done*.

대시보드는 runs/*.json만 읽는다. CONVERGED만 green. CAPPED/ESCALATE/AWAITING_HUMAN은 절대 green으로 렌더되지 않는다.

## Generate it

From the harness folder (engine vendored as `harness_control/`):
```bash
python3 -m harness_control.dashboard runs/ -o dashboard.html --title "<harness name>"
```
(In this repo, prefix `PYTHONPATH=plugins/office-harness/engine`.) Then open `dashboard.html`, or use the preview tools to screenshot it for the user.

## What it shows (and why each matters)

- **Latest verdict + summary** — runs, CONVERGED %, **escalation rate** (a rising rate is itself a signal worth surfacing).
- **Human queue** — every `AWAITING_HUMAN` run with its reason; this is the checkpoint backlog, never hidden behind a green check.
- **Per-run row** — verdict (colored) + reason · verifier exit · eval total/cutoff (⚠️ if honesty floor unmet) · **provenance badge** (`N recomputed · N copied · N def-dep`, so exit-0 never reads as "all claims verified") · **freshness** (stale sources flagged even on a CONVERGED run) · **budget burn** (loop/cost/time vs cap; at-cap is highlighted).
- **Trend sparkline** — eval total per run, bar colored by verdict.

## Your job

1. Run the generator against `runs/`.
2. Verify it rendered (bytes > 0; the expected verdict pills present). Screenshot or open it for the user.
3. Read the dashboard back to the user in one paragraph: latest verdict, anything in the human queue, any stale source or at-cap budget, and the escalation-rate trend. Point out what needs a human, not just what's green.

> If there are no runs yet, the dashboard renders an empty state — run `/harness-run` first.
