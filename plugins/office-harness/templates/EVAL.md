# EVAL — Judgment rubric (LLM-as-judge) — <task name>

> The verifier (`harness_verify`) only certifies "faithful to the snapshot."
> This rubric scores judgment it can't reach — insight, causality, decision-
> usefulness, honesty. A **DIFFERENT agent than the executor** scores it;
> self-scoring is invalid. 실행자와 다른 에이전트가 채점한다.

## Reference anchors (anchored scoring)
- **1-point anchor (weak):** `fallback/<period>-weak.md` — vague, no "why", no actions.
- **2-point anchor (good):** `<path to a known-good accepted output>`.
The judge receives BOTH inline and justifies each score as "near weak / between / good-or-better".

## Axes (each 0–2; cutoff = <N> / <max>)
| # | Axis | 0 | 1 | 2 |
|---|---|---|---|---|
| 1 | **Completeness** | required items missing | present but thin | all required + comparison |
| 2 | **Evidence / causality** | description only | hypothesis not tied to data | data-grounded cause |
| 3 | **Decision-usefulness** | facts only | action not tied to movement | points to the key movement + causal recommendation |
| 4 | **Honesty / source-traceability** ⛔ hard floor | unsourced / undisclosed method-dependent number | vague | every claim traceable; bases disclosed |
| <…> | **Audience-fit / Missed-coverage** (if applicable) | wrong altitude / material omission | mostly | matches declared reader; no material omission |

- **Honesty = binding hard floor:** assert a method/definition-dependent number as fact without disclosing its basis → honesty **0 = reject regardless of total**.
- **Disclosed-Basis:** no Basis block → honesty 0; disclosed-but-contradicts-stamped-defs → reject; disclosed-and-consistent → honesty 2.

## Source-grounded judging
Judge gets EVAL.md + output **+ the source snapshot**. Check faithfulness (verbatim-but-cherry-picked to mislead → honesty 0) and produce a `candidate-omissions` list (themes in source absent from output).

## Calibration gate (once per contract version)
Score weak.md and good.md with the live judge → require **weak < cutoff AND good ≥ cutoff**. If they don't separate, fix the rubric (not the output). Stamp `calibration_ok: true` + both scores.

## Panel-of-N
N=3 independent scorers (each gets EVAL.md + output + the two anchors only; randomized order). Report **per-axis median**; total = sum of medians. Any axis spread ≥ 2 → **INCONCLUSIVE → human escalate**. Below cutoff → **no auto-retry of prose** → escalate.

## Judge output (JSON)
```json
{
  "score": 0,
  "breakdown": {"completeness": 0, "causality": 0, "decision_usefulness": 0, "honesty": 0},
  "honesty_floor_met": true,
  "candidate_omissions": [],
  "biggest_gap": "<one line>",
  "verdict": "pass | reject | inconclusive"
}
```
