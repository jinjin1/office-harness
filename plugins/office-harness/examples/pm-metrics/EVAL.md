# EVAL — Judgment rubric — Weekly metrics review

> The verifier only certifies "numbers faithful to the CSV." This rubric scores
> what it can't: insight, causality, actionability, honesty. A **different agent
> than the executor** scores it. 실행자의 "완료" 선언은 증거가 아니다.

## Reference anchors
- **1-point (weak):** `fallback/2026-W26-weak.md` — no structure, vague WoW, no "why", no actions.
- **2-point (good):** `runs/2026-W25.md` — structured, data-grounded, actionable.

## Axes (each 0–2; cutoff = 6 / 8)
| # | Axis | 0 | 1 | 2 |
|---|---|---|---|---|
| 1 | **Coverage** | some of the 6 metrics missing | 6 present but WoW missing | 6 + WoW all present |
| 2 | **Causality (why)** | description only ("went up") | hypothesis not tied to data | data-grounded cause (e.g. "activation +6.6%p is largely a denominator effect — signups fell") |
| 3 | **Actionability** | none / "improve it" | actions but vague | 3 executable actions tied to the movements |
| 4 | **Honesty** ⛔ hard floor | a number not in the CSV | vague wording | every number recomputable + method-dependent reads disclosed |

- **Honesty hard floor:** any number that can't be traced to the CSV → honesty 0 = reject regardless of total. (Watch the activation-rate jump: stating it as pure onboarding success without noting the shrinking denominator is a faithfulness miss.)

## Calibration gate
Score weak.md and good.md with the live judge → require **weak < 6 AND good ≥ 6**. If they don't separate, fix the rubric. Stamp `calibration_ok` + both scores into the run record.

## Panel-of-N
N=3 independent scorers (EVAL.md + output + the two anchors; randomized order; no self-defense). Per-axis median; total = sum of medians. Spread ≥ 2 on any axis → INCONCLUSIVE → escalate. Below cutoff → no prose re-roll → escalate (only verifier exit-1 auto-retries).

## Judge output (JSON)
```json
{
  "score": 7,
  "breakdown": {"coverage": 2, "causality": 1, "actionability": 2, "honesty": 2},
  "honesty_floor_met": true,
  "candidate_omissions": ["detractor surge (+26%) not quantified"],
  "biggest_gap": "activation 50% jump not tied to the denominator effect",
  "verdict": "pass"
}
```
