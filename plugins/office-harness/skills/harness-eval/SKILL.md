---
name: harness-eval
description: "Build the EVAL.md judgment rubric for an office-harness — the gate that scores what the deterministic verifier cannot (insight, causality, decision-usefulness, honesty). Uses reference-anchored scoring (weak/good fixtures), a calibration gate, an honesty hard-floor, source-grounded judging, and panel-of-N median scoring. Use after /harness-verify, or when a harness's rubric needs writing or calibrating. Triggers: \"/harness-eval\", \"build the rubric\", \"EVAL.md 작성\", \"평가자 만들기\", \"calibrate the rubric\"."
---

# /harness-eval — the judgment gate

The verifier only certifies "faithful to the snapshot." The evaluator scores **judgment the verifier can't reach** — and a **different agent than the executor** does the scoring (self-scoring is invalid). For pure-judgment (bucket D) tasks, **the rubric IS the metric.**

검증자가 못 잡는 판단(통찰·인과·의사결정 유용성·정직성)을 채점한다. 실행자와 다른 에이전트가 채점한다.

## Build EVAL.md (template: `${CLAUDE_PLUGIN_ROOT}/templates/EVAL.md`; reference: `examples/pm-metrics/EVAL.md`)

### 1. Reference anchors (anchored rubric — not abstract 0–2)
Commit two fixtures and score each axis *relative to them*:
- `fallback/<period>-weak.md` — a real below-cutoff output (vague, no "why", no actions). **The 1-point anchor.**
- a known-good accepted output. **The 2-point anchor.**
Each axis cites the anchors: e.g. *Causality* — 0 = description only (below weak) / 1 = hypothesis not tied to data (weak-level) / 2 = data-grounded cause (good-level).

### 2. Axes (3–6 + hard floor) — derive from GOAL
Completeness · Evidence/logic · **Honesty/source-traceability (almost always; hard floor)** · Decision-usefulness · Audience-fit · (if applicable) Missed-coverage.
- **Honesty = binding hard floor:** asserting a method/definition-dependent number as fact without disclosing its basis → honesty **0 = reject regardless of total.** This gives teeth to the verifier's "method-dependent → WARN".
- **Disclosed-Basis:** no Basis block (from GOAL) → honesty 0; disclosed-but-contradicts-stamped-defs → reject; disclosed-and-consistent → honesty 2. *A disclosed, debatable definition is OK (reader can push back); an undisclosed one launders judgment as fact.*

### 3. Calibration gate (once per contract version)
Have the live judge score weak.md and good.md. Require **weak < cutoff AND good ≥ cutoff.** If the rubric can't separate them, **the rubric is miscalibrated — fix the rubric, not the output.** Stamp `calibration_ok: true` + the two fixture scores into the contract-version record.

### 4. Source-grounded judging (don't skip — v2's fatal gap)
The judge receives EVAL.md + the output **+ the source snapshot the output was built from.**
- **Faithfulness:** check each load-bearing claim against what the source actually says (verbatim-but-cherry-picked to mislead → honesty 0).
- **Missed-coverage axis:** judge produces a structured `candidate-omissions` list (themes in the source absent from the output).

### 5. Panel-of-N
N=3 independent scorers (each gets EVAL.md + output + the two fixtures only; no author self-defense; randomize output order to kill position bias). The scoring is the agents' job; the **aggregation is deterministic** — feed the N score objects to `harness_control.panel.aggregate(scores, cutoff=…, honesty_axis="honesty", honesty_floor=2)`, which returns **per-axis median**, total = sum of medians, `max_axis_spread`, and `gate`. **Variance escalation:** any axis with spread ≥ 2 → INCONCLUSIVE → human escalate. **Soft-gate, no auto-retry:** below-cutoff does NOT loop (re-rolling prose = reward-hacking) → escalate. Only verifier exit-1 is auto-retried.

## Output + review
Write EVAL.md with the axes, anchors, cutoff, honesty floor, panel config, and the JSON the judge must emit (`{score, breakdown, biggest_gap, honesty_floor_met, verdict}`). Run the calibration gate now. **Surface it for review:** send `EVAL.md` (SendUserFile) and report the two fixture scores (weak < cutoff, good ≥ cutoff) so the user can see the rubric separates good from bad. If an axis or cutoff is judgment-laden, confirm it with **AskUserQuestion**. Write EVAL.md's prose in **the user's language** (the one they write to you in — never a hardcoded default), glossing key terms in English on first use; the JSON keys the judge emits and the verdict strings stay canonical English.

## The harness is now built — make using it easy (final handoff)

`/harness-eval` is the last build step. Once the rubric calibrates, tell the user the harness is complete and **show them exactly how to drive it**, in plain language:

1. Point them to **`HOWTO.md`** in their folder (scaffolded by `/harness-init`) — their durable, plain guide. Offer to open it (`open <folder>/HOWTO.md`) or send it.
2. Give the **one reusable per-cycle prompt** they can copy-paste every week/month, filled with their real paths:
   > GOAL.md 계약대로 `<source>` 에서 `<output>` 를 써줘. verify가 통과(exit 0)할 때까지 고쳐서 다시 돌리고, 통과하면 EVAL.md로 (작성자가 아닌) 평가자가 채점하게 해줘. 매 단계 산출물은 핵심 요약을 응답에 보여주고 파일로도 보내 검토하게 해줘.
3. Remind them what green means and does not mean: CONVERGED = format-clean + on-source + review-ready, **not** "this is great" — and irreversible outputs stop at `AWAITING_HUMAN` for their sign-off.
4. Then offer the first real run: *"지금 첫 실행을 해볼까요? `/harness-run`"*.
