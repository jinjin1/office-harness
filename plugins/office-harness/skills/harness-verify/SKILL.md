---
name: harness-verify
description: "Build and dry-run the deterministic verifier for an office-harness by filling a declarative config (no bespoke Python) and running the shared engine. Selects the applicable checks from the 6-check menu based on the task's router bucket, then meta-verifies bidirectionally (known-good must exit 0, known-bad must exit 1/2). Use after /harness-goal, or when a harness's verify config needs writing, fixing, or re-running. Triggers: \"/harness-verify\", \"build the verifier\", \"verify config 작성\", \"검증자 만들기\", \"run the verifier\"."
---

# /harness-verify — the deterministic gate (declarative, no bespoke code)

The verifier is **one audited, stdlib-only engine driven by a declarative config** — the user (a non-coder) edits readable JSON, never task-specific Python. The engine is vendored into the harness folder as `harness_verify/`. You fill `harness.config.json`.

검증자는 작업마다 코드를 짜지 않는다. 사용자는 읽을 수 있는 config(JSON)만 채우고, 감사된 단일 엔진이 검사를 돌린다.

## The 6-check menu — pick by router bucket

Set `"checks": [...]` in `harness.config.json` to the applicable subset. Config reference: `${CLAUDE_PLUGIN_ROOT}/templates/harness.config.json` and `docs/ENGINE.md`.

| # | check id | catches | typical bucket |
|---|---|---|---|
| ① | `numeric_recompute` | wrong numbers + **direction-contradiction** (prose says "up", data fell) | A |
| ② | `citation` | claims whose tokens aren't verbatim at the cited source span; unanchored facts | B |
| ③ | `coverage` | required items (a filter over the source) missing from the output | B/C |
| ④ | `schema` | malformed structure: missing heading, wrong columns/cardinality/labels | all |
| ⑤ | `membership` | out-of-vocabulary categories; **definition-version drift** (defs.json hash) | C |
| ⑥ | `freshness` | stale / hash-mismatched sources; broken joins across sources | multi-source |

- Express custom metric definitions as **plain arithmetic over column names** (e.g. `(promoters - detractors) / responses * 100`) — the engine evaluates them safely. No code.
- Pull everything you can to ① and ④. Method-dependent numbers get a WARN here and are scored by the honesty axis in `/harness-eval` — never silently passed.
- If a needed check genuinely can't be expressed in config, that's the rare **escape hatch**: a small custom check, flagged `custom-check (unaudited)` on the dashboard. Prefer config.

## Exit-code discipline (wired into the engine)

- **exit 0** — clean: every recomputable claim faithful to the snapshot.
- **exit 1 FIXABLE** — single-source value/sign/citation miss. **The only thing `/harness-run`'s loop retries.**
- **exit 2 ESCALATE** — can't-run / human needed: missing/stale source, malformed schema, join failure, OOV, def-version mismatch, dead anchor. The loop must not burn budget here.

## Workflow

1. Read GOAL.md's machine-checkable region. Fill `harness.config.json`: `sources`, `schema` (headings/tables/labels), and the bucket's checks.
2. **Dry-run** against the current/example output:
   `cd <harness-folder> && python3 -m harness_verify <output.md> --config harness.config.json`
   (add `--now YYYY-MM-DD` only if using `freshness`, to stay deterministic).
3. **Bidirectional meta-verify (required) — the verifier must be tested too:**
   - **known-good** fixture → must exit **0**. (Use a hand-correct output, e.g. last period's accepted run.)
   - **known-bad** fixture → must exit **1 or 2**. Plant a realistic error (wrong number, flipped sign, missing required row). Put fixtures in `fallback/`.
   - If known-good ≠ 0 or known-bad = 0, **the verifier is wrong — fix the config/engine, not the output.**
4. **Surface the result for review:** show the user the engine's audit output inline and the meta-verify table (✅/❌ per fixture: good→0, bad→1/2), and send `harness.config.json` (SendUserFile) so they can see the readable rules. Confirm the gate is trustworthy before moving on. If a check choice or a definition (vocabulary, unit, cutoff) is ambiguous, ask with **AskUserQuestion** rather than guessing.

When the gate is proven, point the user to the next step with a copy-paste line: *"이제 품질 게이트(루브릭)를 만들어요: `/harness-eval`"*. (The verifier only certifies "faithful to snapshot", never "true about the business" — that's what `/harness-eval` adds.)
