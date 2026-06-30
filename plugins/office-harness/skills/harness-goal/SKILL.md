---
name: harness-goal
description: "Turn a scaffolded office-harness draft into a GOAL.md contract. Defines end state, the machine-checkable region (fixed format), the Declared-Basis block for method-dependent numbers, coverage predicates, budget, the two-gate definition of done, and any human checkpoint. Use after /harness-init, or whenever a harness's GOAL.md contract needs writing or tightening. Triggers: \"/harness-goal\", \"write the GOAL contract\", \"GOAL.md 작성\", \"계약 정의\"."
---

# /harness-goal — write the contract

GOAL.md is **not a prompt — it is a contract.** The agent measures its own exit conditions against it and never declares "done" before passing both gates. **The model's self-report is not evidence; passing the gates is.**

GOAL.md은 프롬프트가 아니라 계약이다. 게이트 통과만이 완료의 증거다.

## What you produce

Open the scaffolded `GOAL.md` and fill these sections (template: `${CLAUDE_PLUGIN_ROOT}/templates/GOAL.md`; reference: `${CLAUDE_PLUGIN_ROOT}/examples/pm-metrics/GOAL.md`):

1. **End state** — Output (one file + path), Source (separate, agent-read-only), Baseline/comparison. One sentence summarizing what is made from what, judged how.
2. **Required content** — sections in order. Pin the **machine-checkable region** to a fixed format (a table / JSON block / named fields). This is what the verifier parses — be exact about labels, columns, units, ordering.
3. **Constraints** — format, units, naming, sorting. Spell out the unit traps (e.g. for metrics: level metrics WoW=%, ratio metrics=%p, NPS=absolute points — the most-missed one).
4. **Declared-Basis block** (required for buckets B/C/D) — every number whose size depends on method/definition declares its basis inline (forecast method / runway basis / attribution model+lookback / SLA clock / stage weights / comparison window). Add a one-line sensitivity where you can ("lookback=14d flips this to −X"). The honesty axis scores this block.
5. **Coverage predicate** (when applicable) — the set the report MUST address, expressed as a *filter over the source* (e.g. `status != Done AND priority == High`). This becomes the coverage gate, not a rubric hope.
6. **Budget** — max N loops / time / token-cost cap.
7. **Definition of Done = two gates** — verifier exit 0 **AND** evaluator ≥ cutoff. No "done" before both. (Stop is the typed verdict from `/harness-run`.)
8. **Human checkpoint** (when applicable) — declare it if the output is irreversible/judgment-binding (stakeholder send, vendor decision, budget move, regrettable-attrition flag). The loop will stop and require a human sign-off file.

## How to work

- Pull the interview answers and the router verdict from `/harness-init` into concrete contract text.
- The **machine-checkable region** is the hinge between this step and `/harness-verify`: whatever format you pin here is exactly what the verifier config will parse. Make it unambiguous (exact heading text, exact column labels, allowed cell formats). Do **not** write the answers into GOAL.md — placeholders only; filling them is the agent's job and correctness is the verifier's call.
- Keep it readable by a non-engineer. Mirror the example's *altitude*, but write the contract in **whatever language the user is using** (English, Korean, Japanese, …), glossing key terms with their English equivalent on first use — e.g. `verificador(verifier)`. The pm-metrics example is EN+KO only because *its* user was Korean; follow *your* user's language instead. Field labels, config keys, and verdict strings stay canonical English.
- **Ask, don't assume.** If a unit rule, the exact output format, the cutoff, or whether the output is irreversible is unclear, ask with **AskUserQuestion** before writing it into the contract.

## Review + hand off

1. **Surface the contract for review:** send the user the finished `GOAL.md` (SendUserFile) so they can open it, and summarize in plain language the end state, the machine-checkable region, and the two gates. A contract the user hasn't read is not agreed.
2. Get an explicit thumbs-up (or revise per their feedback) before moving on.
3. Point to the next step with a **copy-paste line**: *"검증자(결정론 게이트)를 만들 차례예요: `/harness-verify`"* (or *"`harness-verify` 단계 진행해줘"* if not installed as a command).
