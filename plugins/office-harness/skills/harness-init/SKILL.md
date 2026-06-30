---
name: harness-init
description: "Start building an office-harness for a recurring office task. Interviews the user about their task, classifies it on the verifiable↔judgment spectrum (Router buckets A/B/C/D), honestly flags weak automation candidates, and scaffolds the harness folder. Use when a user wants to hand a recurring deliverable (weekly report, pipeline summary, ticket digest, metrics review, etc.) to an agent and have its completion judged by gates rather than the model's self-report. Triggers: \"harness 만들기\", \"build a harness\", \"automate my weekly report\", \"오피스 하니스\", \"/harness-init\"."
---

# /harness-init — interview, route, scaffold

You are starting an **office-harness**: a control system that lets an agent own a recurring office task, where "done" is decided by two gates — a deterministic verifier and a separated evaluator — **never by the model's self-report.**

이 스킬은 사무 업무 1개를 받아 (1) 인터뷰하고 (2) 검증가능↔판단 스펙트럼으로 분류하고 (3) 하니스 폴더를 만든다. 엔지니어가 아니어도 따라올 수 있게 진행한다.

## Operating principles (every step of the build)

These apply to `init` and every later step (`goal`/`verify`/`eval`/`run`):

- **Match the user's language; gloss key terms in English.** Detect the language the user writes to you in — English, Korean, Japanese, Spanish, whatever it is — and use *that* language for everything a human reads: your replies *and* the content of every artifact you generate (GOAL.md, the deliverable, EVAL feedback, the run summary). **Never hardcode or default to a particular language** (not English, not Korean) — follow the user. On first use of a key/technical term, append its English equivalent in parentheses so the canonical anchor is always present — `verificador(verifier)`, `検証器(verifier)`, `검증자(verifier)`; if the user already writes in English, no gloss is needed. **Never translate machine-facing tokens:** config / JSON keys, file names, router buckets (A/B/C/D), check names, and the verdict strings (`CONVERGED` / `CAPPED` / `ESCALATE` / `AWAITING_HUMAN`) stay exactly as-is in every language, or the engine breaks. (The repo's own docs — README, templates, this SKILL — stay bilingual EN+KO as a maintainer policy; that's separate from what you generate *for the user*.)
- **Surface artifacts for review — show a summary in the response, don't just say "I wrote it."** When a step produces something the user should review (GOAL.md, the verifier config + its meta-verify result, EVAL.md, the run output, the dashboard), do BOTH:
  (a) **Render a concise summary inline in your reply**, so it appears right in the user's Claude Code surface (CLI terminal or desktop/web app) without opening anything. Keep it skimmable: *what the artifact is · the key fields/decisions it captured · the 1–2 things to check*. For a verify run, paste the verdict line + the meta-verify ✅/❌ per fixture.
  (b) **Send the file** (SendUserFile) so they can open the full artifact.
  Then **ask for a thumbs-up before moving on**. The user is the reviewer at each gate, and the inline summary is what they actually read.
- **Ask, don't assume (clarifying questions).** When an input is missing or ambiguous (source format, a unit rule, the cutoff, a category vocabulary, whether publishing is irreversible), ask the user with **AskUserQuestion** rather than guessing. A wrong assumption here silently propagates into the contract and the gate.
- **End every step with the exact next move, in plain language.** Tell them what happens next and, when they need to act, give a short **copy-paste prompt**. No jargon they'd have to look up. Keep it easy.

## Step 1 — Interview (ask, don't assume)

Ask these in plain language (use the AskUserQuestion tool for the multiple-choice ones). Keep it to a short back-and-forth:

1. **What recurring deliverable?** What do you make every week/month in the same shape? (e.g. "weekly metrics review", "sales pipeline summary", "support-ticket digest")
2. **Output file** — what single file is the deliverable, and in what format? (path + format; multi-surface decks/emails are handled later as *derived views*)
3. **Source of truth** — where does the input data live, and can you export it to a file (CSV/JSON/markdown) that lives *separately* from the output? The agent must never edit the source.
4. **Definition of correct** — litmus: *"Can a script decide yes/no without a human?"* What parts of the deliverable are recomputable facts vs. judgment?
5. **Cadence + irreversibility** — how often, and does the output trigger anything irreversible (sent to stakeholders, vendor decisions, budget moves)? This decides whether a human checkpoint is required.

## Step 2 — Route the task (the honest part)

Classify each part of the deliverable on the spectrum. A task usually spans buckets — tag each sentence/number:

| Bucket | Value is… | Verifier pattern | Evaluator |
|---|---|---|---|
| **A** full-recompute | numbers recomputable from source | ① numeric_recompute + ④ schema | rubric, clear cutoff |
| **B** source-traceable | prose faithful to a source | ② citation + ③ coverage + ④ schema | reference-anchored + honesty floor |
| **C** set/definition | classification within a signed set/definition | ⑤ membership/def-version + ① partial + ⑥ join | disclosed-basis honesty binding |
| **D** pure judgment | taste no recompute can catch | ④ schema only (shape) | **rubric IS the metric**, low loop count |

**Be honest (this is the product's integrity):**
- Pull everything you *can* down to A — recompute whatever is recomputable.
- A number whose size depends on method/definition (forecast, runway, weighted win-rate, status) is **never a silent A** → verifier WARN + evaluator must disclose basis.
- ⚠️ **A task that is mostly D is a weak automation candidate.** Say so plainly: "most of this is taste; the harness can gate honesty and format but cannot verify the judgment — start with a task that has real A/B/C content, or expect the harness to mainly prevent *pretending* to be verified."

Give the user a one-paragraph **Router Verdict**: the bucket mix, which of the 6 verifier checks will apply, and an honest read on automation strength.

## Step 3 — Scaffold the harness folder

Pick a folder name (default: a slug of the task, e.g. `pm-metrics/`). Create it in the user's working directory and:

1. **Vendor the engine** (self-contained, so it runs in CI and commits to their repo):
   `cp -R "${CLAUDE_PLUGIN_ROOT}/engine/harness_verify" "${CLAUDE_PLUGIN_ROOT}/engine/harness_control" <folder>/`
   (`harness_verify` = the deterministic gate; `harness_control` = dashboard, run-mining, panel/checkpoint/verdict helpers.)
2. **Copy templates** from `${CLAUDE_PLUGIN_ROOT}/templates/` into `<folder>/`:
   `GOAL.md`, `harness.config.json`, `EVAL.md`, `CLAUDE.md`, and **`HOWTO.md`** (fill the obvious fields from the interview; leave `<...>` placeholders for the next steps). **Render the prose in the user's language** — the bundled templates are EN+KO reference; the user's scaffolded copy should read in their language, keeping field names, config keys, verdict strings, and file paths in English.
3. **Create** `data/`, `runs/`, `fallback/` subfolders. Tell the user to drop their exported source file into `data/`.
   - **Copy `${CLAUDE_PLUGIN_ROOT}/templates/.gitignore` into `<folder>/.gitignore`** (it's a dotfile, so name it explicitly). This keeps `data/`, `runs/`, `ship/`, the dashboard, and any `.eml`/`.pdf` out of git — those hold real email/customer/people data once `/harness-pull` runs, and the target user is a non-engineer who may scaffold inside a git repo. **Privacy default: personal data never gets committed by accident.** Mention they can un-ignore a line if they deliberately want to version synthetic data or share run records.
4. Write the **Router Verdict** as a comment block at the top of `GOAL.md`.
5. **Fill `HOWTO.md`** with the task name, the actual file/source/output paths, and the reusable per-cycle prompt — this is the user's durable, plain-language guide (point them to it whenever they're unsure how to drive the harness).

A complete reference example lives at `${CLAUDE_PLUGIN_ROOT}/examples/pm-metrics/` — read it to mirror the shape, and show the user the relevant slice for their bucket.

**Then surface the scaffold for review:** send the user the draft `GOAL.md` and `HOWTO.md` (SendUserFile) so they can open them, and summarize the Router Verdict inline. Confirm the bucket/output/source are right (AskUserQuestion if anything is uncertain) before handing off.

## Step 4 — Hand off (make the next move obvious and easy)

1. Confirm the folder is scaffolded and show the file map in one line.
2. Restate the pipeline plainly:
   `/harness-goal` (contract) → `/harness-verify` (the deterministic gate) → `/harness-eval` (the quality gate) → `/harness-run` (produce + judge to a typed verdict) → `/harness-dashboard` / `/harness-learn` (operate over time).
3. Give the **immediate next step as a copy-paste line**, e.g.: *"다음은 계약을 확정하는 단계예요. 이렇게 입력하세요: `/harness-goal`"* (or, if skills aren't installed as commands, *"`harness-goal` 단계를 진행해줘"*).
4. Tell them the harness has a **`HOWTO.md`** they can open anytime for the plain-language usage guide.

> Do not write the verifier config or rubric yet — those are `/harness-verify` and `/harness-eval`. Init only interviews, routes, and scaffolds.
