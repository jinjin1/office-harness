---
name: harness-learn
description: "Mine an office-harness's runs/*.json for recurring mistakes and promote them to role-keyed learned rules in CLAUDE.md with a double guard (a code check + a memory rule). Promotion is deterministic — a mistake qualifies only when the same failure signature recurs in K≥3 distinct runs. Use after several runs have accumulated, during a retrospective, or when the same error keeps reappearing. Triggers: \"/harness-learn\", \"mine the runs\", \"promote a learned rule\", \"학습된 룰\", \"반복 실수 정리\", \"retro\"."
---

# /harness-learn — promote recurring mistakes into guarded rules

Capture repeated mistakes **per role_type** and promote each with a **double guard**. The key discipline: **mine `runs/*.json`, not memory**, and promotion is deterministic — **K≥3 recurrences across distinct runs.**

메모리가 아니라 runs/*.json을 마이닝한다. K≥3 재발만 승격. 메모리만 있는 룰은 reminder일 뿐 → 코드 가드 백필 대상.

## Step 1 — Mine
```bash
python3 -m harness_control.learn runs/ --k 3 [--role <role_type>]
```
(In this repo, prefix `PYTHONPATH=plugins/office-harness/engine`; add `--json` for structured output.) It returns rule candidates: each failure signature (a verifier finding `check/code[/locus]`, or an evaluator axis scoring below max) that appears in ≥3 distinct runs, with the basis run-ids and a guard hint.

> For mining to work, `/harness-run` must record the findings the loop had to fix in each run's `verifier_findings` (not just the final clean state). The example records show the pattern.

## Step 2 — Promote (double guard, required)
For each rule-worthy candidate, add to the harness's `CLAUDE.md` under `## Learned rules (run-mined)`:
```
- <one-line rule>. (basis: runs <ids>; Kx) [guard: <check id> + memory]
```
A rule needs **both**:
1. **A code guard** — a check in `harness.config.json` that turns the mistake into exit-1/2. A verifier candidate already has one (name it). An **evaluator-axis** candidate is "memory only" → **backfill a config check where you can** (e.g. a coverage filter, a schema cell pattern, a direction screen) so the rule has teeth; if it's irreducibly judgment, say so explicitly.
2. **A memory rule** — the one-line rule in CLAUDE.md the agent reads each session.

## Step 3 — Definition-version stamping (for definitional mistakes)
If the recurring mistake is a definition/weight/mapping drift (win-rate window, stage weights, attribution lookback, SLA clock, a category map), don't just write prose — promote it to a **versioned, human-signed `defs.json`** and enable the `membership.definition_version` check so a silent change to the definition fails with exit-2 and bumps `definition_version`.

## Step 4 — Report
Tell the user which rules you promoted, the basis (run-ids + K), each guard, and flag any "memory-only" rules that still need a code-guard backfill. Don't invent rules below the K threshold — surface them as "watching" at most.
