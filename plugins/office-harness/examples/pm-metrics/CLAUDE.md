# Project rules — Weekly metrics review

> Rules the agent reads every session. `/harness-learn` promotes a rule here when
> a mistake recurs across K≥3 runs — with a code guard, not memory alone.

## Output rules
- Save the review to `runs/<year>-W<week>.md` (e.g. `runs/2026-W26.md`).
- Compute every number from `data/metrics.csv` only. No outside knowledge / estimates.
- Always end with `## Verification Table` (the verifier parses it).

## Writing rules
- Headline = one sentence. Each metric gets a one-line data-grounded "why".
- Actions start with an executable verb.

## Learned rules (run-mined)
> Format: `- <rule>. (basis: runs <ids>; Kx) [guard: <check id> + memory]`
- **NPS WoW is absolute points, not % or %p** (e.g. 35.5 → 31.3 is `-4.2`, not `-11.8%`).
  (basis: W22–W25, 4 runs; the verifier flagged NPS WoW every time.) [guard: numeric_recompute kind=points + memory]
- **Ratio metrics (전환율·활성화율·리텐션) WoW is %p**, not % (relative change).
  [guard: numeric_recompute kind=ratio wow=pp + memory]
- If detractors surge ≥20% WoW, raise an NPS warning in the headline. [guard: memory; backfill a code guard]
