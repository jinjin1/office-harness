---
name: harness-run
description: "Execute one run of an office-harness — the agent produces the output, the deterministic verifier runs, fixable failures are retried within budget, the separated evaluator scores, and a typed verdict (CONVERGED / CAPPED / ESCALATE / AWAITING_HUMAN) is computed and recorded to runs/<id>.json. Enforces that \"done\" requires BOTH gates, and stops at a human checkpoint for irreversible outputs. Use to run/produce the deliverable once the harness is built. Triggers: \"/harness-run\", \"run the harness\", \"produce this week's report\", \"하니스 실행\", \"이번 주 리뷰 생성\"."
---

# /harness-run — execute the loop (only CONVERGED is done)

The loop **never terminates on verifier exit-0 alone.** Each iteration computes a **typed verdict**; only **CONVERGED** is done. The model's "I'm finished" is not a verdict.

루프는 검증자 exit-0만으로 끝나지 않는다. 매 반복마다 typed verdict를 계산하고, CONVERGED만 완료다.

## The loop

1. **Produce.** Read GOAL.md. Drop/refresh the source snapshot in `data/`. Write the output to the path GOAL.md declares, filling the machine-checkable region exactly. **Recompute every recomputable number from the source — never estimate.**
2. **Verify (hard gate).** `python3 -m harness_verify <output> --config harness.config.json` (+ `--json` to capture the result, + `--now` if freshness is used).
   - **exit 2 ESCALATE** → stop. Do not retry (the agent can't fix a missing/stale/malformed source). Record verdict `ESCALATE` + reason.
   - **exit 1 FIXABLE** → fix **only the flagged claims** by recomputing from the source, then re-run. Repeat up to `N_hard` (GOAL budget).
   - **exit 0** → proceed to the soft gate.
3. **Evaluate (soft gate).** Have a **different agent** score the output with EVAL.md (panel-of-N, source-grounded — see `/harness-eval`). Aggregate the N judge score objects **deterministically**:
   `harness_control.panel.aggregate(scores, cutoff=…, honesty_axis="honesty")` → per-axis median, total, `max_axis_spread`, and `gate` ∈ pass/reject/inconclusive. Below cutoff → **do not re-roll prose** (max `N_soft`, usually 0–1); escalate instead. Honesty hard-floor must be met.
4. **Typed verdict** (the loop's last act — write it to the run record). Compute it deterministically with `harness_control.runrecord.compute_verdict(verifier_exit=…, eval_gate=…, no_new_findings=…, budget_exhausted=…, checkpoint_required=…, checkpoint_decision=…)`:
   - **CONVERGED (= done):** verifier exit 0 **AND** eval ≥ cutoff with all hard-floor axes met **AND** no_new_findings (this run's failure lists are empty and not worse than the prior run — fixing one thing while breaking another is not CONVERGED).
   - **CAPPED:** budget (N/time/cost) exhausted before CONVERGED. **Not done** — an escalation outcome.
   - **ESCALATE:** verifier exit-2, or below-cutoff after the soft-gate budget, or verdict oscillation (fixed then re-broke across two loops). Also early-stop if 2 consecutive loops have the same failure set and same eval total (`stalled`).
   - **AWAITING_HUMAN:** a human checkpoint is pending (next section).

## Human-in-the-loop checkpoint (deterministic — the model isn't trusted to self-approve)

If GOAL.md declares a checkpoint (irreversible / judgment-binding output) or the verdict is ESCALATE/CAPPED or honesty flagged an undisclosed method-dependent number:
- The agent writes `runs/<id>/CHECKPOINT_REQUEST.json` `{verdict, residual_failures[], judgment_claims_needing_signoff[], proposed_action, ts}`.
- A human writes `runs/<id>/CHECKPOINT_SIGNOFF.json` `{decision: approve|revise|reject, approver, ts, notes}` — **the agent cannot write this file** (same isolation rule as the source).
- Check the effective status deterministically with `harness_control.checkpoint.status(run_dir, required=True, now=…, sla_days=…)`. If required and absent or not `approve` → **HARD BLOCK:** status `awaiting-human`, not published to derived surfaces, never rendered green.

## Record the run

Assemble and write the canonical record with `harness_control.runrecord.build(...)` + `write(path, record)` — pass the verifier's `--json` result, the panel result, and the loop/budget/checkpoint dicts. **Record the findings the loop had to fix in `verifier_findings`** (not just the final clean state) so `/harness-learn` can mine recurring mistakes. Also pass **`output_sha256`** (the sha256 of the deliverable file) so a later `/harness-ship` can bind the shared package to the exact bytes that were verified. The dashboard reads `runs/*.json` and **CAPPED / ESCALATE / AWAITING_HUMAN never render green.** (Schema: `docs/ENGINE.md`.)

Then report to the user, and **surface the artifacts for review** (don't just describe them): send the produced output file (SendUserFile) so they can open and read it, state the verdict in plain language, and — for a CONVERGED draft of an irreversible output — make clear it is **review-ready, not auto-published** (it sits at `AWAITING_HUMAN` until they sign off). If not CONVERGED, explain exactly what a human must handle and why. Offer `/harness-dashboard` to refresh the control surface (and send `dashboard.html` if they want to see it). Write the deliverable's content and your report in **the user's language** (the one they write to you in — never a hardcoded default), glossing key terms in English on first use; the verdict strings, file names, and config keys stay canonical English.

> If the source data or its location is unclear at produce time, ask with **AskUserQuestion** rather than guessing — a wrong source silently poisons every downstream gate.
