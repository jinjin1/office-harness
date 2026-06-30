---
name: harness-schedule
description: "Set up an office-harness to run automatically on a cadence (cron) with an as_of-window skip, a concurrency lock, and dated archives — so a recurring deliverable is produced without re-running on stale data. Use to automate a built, verified harness on a weekly/monthly schedule. Triggers: \"/harness-schedule\", \"run this harness every week\", \"schedule the harness\", \"cron the report\", \"자동 실행\", \"매주 돌려\"."
---

# /harness-schedule — run the harness on a cadence (honestly)

Automate a **built and verified** harness (`/harness-init … /harness-run` already work). Scheduling adds three disciplines so autonomy stays honest.

빌드·검증이 끝난 하니스를 주기 실행한다. 자율 실행이 정직하려면 3가지가 필요하다.

## 1. as_of-window skip (not source-hash skip)
Maturing data means the same window keeps changing, so skipping on a content hash is wrong. Skip on the data's **as_of window** instead: before each scheduled run, ask whether a CONVERGED run already covers this as_of.
```bash
python3 -m harness_control.schedule runs/ --as-of <YYYY-MM-DD> && RUN=1 || RUN=0
# exit 0 = should run · exit 1 = skip (a CONVERGED run already covers this window)
```
Only run `/harness-run` when this says RUN. A prior **non-converged** attempt (ESCALATE/CAPPED/AWAITING_HUMAN) does *not* block a retry — it should re-run.

## 2. Concurrency lock
Guard against overlapping runs (a slow run + the next tick): take a lock file (e.g. `runs/.lock`) at the start and release it at the end; if held, skip this tick. Never let two runs write the same `runs/<id>`.

## 3. Dated archive + maturation
Each run writes its own dated `runs/<id>.json` (never overwrites). For late-arriving data, run with a fixed maturation lag or emit `provisional`, then a later **restated** run shows the delta — don't silently overwrite a matured number.

## Wiring the cron
Use this environment's scheduling (the `/schedule` skill / scheduled-tasks) to run, on the cadence, a small wrapper that:
1. computes the current `as_of`, 2. runs the skip check above, 3. if RUN: takes the lock → `/harness-run` → `/harness-dashboard` to refresh `dashboard.html`, 4. releases the lock.

Pass `--now <as_of>` to `harness_verify` so the freshness check stays deterministic on each scheduled run.

## Honesty rules (do not bypass)
- A scheduled run still obeys the typed verdict: **CAPPED / ESCALATE / AWAITING_HUMAN are not "done"** and must surface (e.g. notify a human, leave the dashboard amber/red) — never auto-publish a non-CONVERGED run to a stakeholder surface.
- A human checkpoint pending → the run stays `AWAITING_HUMAN` across ticks until signed off; the schedule must not auto-approve it.

Report to the user: the cadence, the as_of-window rule, and where non-CONVERGED runs will surface for human attention.
