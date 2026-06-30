<!--
ROUTER VERDICT (filled by /harness-init):
  Bucket mix: <A/B/C/D ...>
  Verifier checks that will apply: <...>
  Automation strength (honest read): <...>
-->

# GOAL (Contract) — <task name>

> This file is **not a prompt — it is a contract.** The agent measures the exit
> conditions below on its own and never declares "done" before passing BOTH
> gates. The model's self-report ("looks correct") is not evidence — passing
> the gates is. / 게이트 통과만이 완료의 증거다.

## 1. End state
| Axis | Value |
|---|---|
| **Output** | `<path>` — a single `<format>` file |
| **Source** | `<path>` — compute every fact from THIS file only; agent never edits it |
| **Baseline / comparison** | `<e.g. this period vs last period>` |

One sentence: **<what is produced, from what, judged how>.**

## 2. Required content (in order)
- `(a)` <section> …
- `(b)` <section> …
- **Machine-checkable region** — pin the exact format the verifier parses
  (heading text, table columns + labels, allowed cell formats, ordering,
  row cardinality). Be exact; this is the hinge to `harness.config.json`.

## 3. Constraints
- Units / formats / naming / sorting rules.
- Spell out the unit traps explicitly (the most-missed ones).

## 4. Declared-Basis block  (required for buckets B/C/D)
Every number whose size depends on method/definition declares its basis inline:
- `<metric>` — basis: `<forecast method / runway basis / attribution+lookback /
  SLA clock / stage weights / comparison window>`; sensitivity: `<one line>`.
> The honesty axis scores this block. Undisclosed method-dependent number = honesty 0.

## 5. Coverage predicate  (if applicable)
The set the report MUST address, as a filter over the source:
`<e.g. status != Done AND priority == High AND points >= 5>`
> Becomes the coverage gate — not a rubric hope.

## 6. Budget
- Max `<N>` loops · time `<T>` · cost/token cap `<C>`.

## 7. Definition of Done = two gates
- [ ] **Verifier:** `python3 -m harness_verify <output> --config harness.config.json` → **exit 0**
- [ ] **Evaluator:** EVAL.md rubric ≥ `<cutoff>` (scored by a DIFFERENT agent; honesty hard-floor met)
> No "done" before BOTH. Stop is the typed verdict from `/harness-run`.

## 8. Human checkpoint  (if applicable)
Required when the output is irreversible / judgment-binding
(`<stakeholder send / vendor decision / budget move / ...>`).
The loop stops at `AWAITING_HUMAN` until a human writes `CHECKPOINT_SIGNOFF.json`.

---
## Discipline
- Never say "done" before both gates pass.
- On verifier failure: don't trust self-report — recompute the flagged ❌ items
  from the source and re-run.
- Verifier = determinism (are the numbers right). Evaluator = judgment
  (insight, actionability, honesty). Overlap both to stop hallucinated success.
