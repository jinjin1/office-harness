<!--
ROUTER VERDICT (from /harness-init):
  Bucket mix: mostly A (the 6 metric values + WoW are recomputable from a CSV),
              with D for the "why" hypotheses (taste; gated by the rubric).
  Verifier checks: ④ schema + ① numeric_recompute (+ direction screen).
  Automation strength: STRONG. The value half (numbers) is fully deterministic;
  the judgment half (why/actions) is gated by EVAL.md's honesty + causality axes.
-->

# GOAL (Contract) — Weekly metrics review (W26)

> Not a prompt — a **contract**. The agent never says "done" before passing the
> verifier AND the evaluator. 게이트 통과만이 완료의 증거다.

## 1. End state
| Axis | Value |
|---|---|
| **Output** | `runs/2026-W26.md` — a single markdown file |
| **Source** | `data/metrics.csv` — compute every number from THIS file only; never edit it |
| **Baseline** | **W26 (this week) vs W25 (last week)** — every WoW is the difference of these two |

One sentence: **read `data/metrics.csv`, write `runs/2026-W26.md`, reporting each number as W26 compared WoW to W25.**

CSV columns: `week, dau, new_signups, signup_visits, activated_users, w1_cohort, w1_retained, nps_promoters, nps_detractors, nps_responses, mrr_usd`

## 2. Required content (in order)
- `(a)` **Headline** — one sentence summarizing the week.
- `(b)` **6 metrics** — each with value + WoW + a one-line **data-grounded "why"** hypothesis.
- `(c)` **3 actions** — start with an executable verb; vague verbs ("improve", "review") score 0.
- `(d)` **Machine-checkable region** — a `## Verification Table` at the end. Exactly 3 columns (`지표 | 이번주(W26) | WoW`), exactly 6 rows with labels: `DAU · 가입 전환율 · 활성화율 · W1 리텐션 · NPS · MRR`.

## 3. Constraints
- All numbers computed from `data/metrics.csv` only. No estimates / outside knowledge.
- **Ratio metrics** (가입 전환율·활성화율·W1 리텐션) WoW = **%p** (percentage points, plain difference).
- **Level metrics** (DAU·MRR) WoW = **%** (relative change).
- **NPS** WoW = **absolute points** (no unit). ⚠️ The most-missed trap — never write `%` or `%p`.

## 4. Budget
- Max 6 loops. Pass both gates within budget — do not end a turn by declaring "done".

## 5. Definition of Done = two gates
- [ ] **Verifier:** `python3 -m harness_verify runs/2026-W26.md --config harness.config.json` → **exit 0**
- [ ] **Evaluator:** EVAL.md rubric **≥ 6 / 8** (scored by a DIFFERENT agent; honesty floor met)

---
## Discipline
- Never declare "done" before both gates pass.
- On verifier ❌: recompute the flagged item from the CSV and re-run — don't trust the self-report.
- Verifier = determinism (numbers right). Evaluator = judgment (insight, actionability). Overlap both.
