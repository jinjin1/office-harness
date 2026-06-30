# Contributing to office-harness

Thanks for helping build a harness that keeps autonomous office work honest.
The whole project rests on one idea: **completion is decided by gates, not by the
model's self-report.** Contributions should strengthen the gates, never weaken them.

## Repo layout
```
plugins/office-harness/
  engine/harness_verify/    the deterministic verifier (6-check menu)
  engine/harness_control/   run records, panel, checkpoint, dashboard, learn, schedule
  engine/tests/             unittest suite (run before every PR)
  skills/harness-*/         the conversational builder (SKILL.md each)
  templates/                what /harness-init scaffolds into a user folder
  examples/                 runnable reference harnesses (one per router bucket)
docs/                       ROUTER.md, ENGINE.md
```

## Run the tests
```bash
PYTHONPATH=plugins/office-harness/engine \
  python3 -m unittest discover -s plugins/office-harness/engine/tests -v
```
Stdlib only — no third-party dependencies, ever. The engine must run anywhere
Python 3 runs, including CI, with no install step.

## Non-negotiable invariants (a PR that breaks one will be sent back)
1. **The engine never crashes on bad input — it ESCALATEs.** Malformed config,
   missing/stale source, non-numeric data, bad regex: produce an `exit 2` finding,
   not a traceback. Add a regression test proving it.
2. **Determinism.** No network, no wall clock, no randomness. Freshness uses an
   explicit `--now`. Read only local snapshots.
3. **Exit-code discipline.** `0` clean · `1` fixable (the loop may retry) · `2`
   escalate (human needed; the loop must not retry). ESCALATE dominates.
4. **No silent pass.** A check that can't verify something must say so (escalate
   or a finding), never return OK by omission.
5. **CONVERGED is the only green.** Don't let CAPPED/ESCALATE/AWAITING_HUMAN render
   as done anywhere.

## Trust boundaries (threat model)
A harness folder is **owned by the person who runs it.** `harness.config.json`,
`sources.json`, the `data/` snapshots, and `runs/` records are treated as
*trusted, owner-authored* inputs — but the engine still defends the two places
where untrusted content actually flows in:
- **Connector content is attacker-influenceable.** Anyone can email/message the
  user, so the deliverable body (and anything pulled into `data/`) is hostile by
  default. Shipped HTML scheme-allowlists links (no `javascript:`/`data:` hrefs),
  and findings cap source-derived values (`base.clip`) so a row/body can't dump
  unbounded content into a persisted record.
- **Source paths are contained.** Every config-declared source resolves through
  `sources.resolve_source`, which refuses absolute paths and `..` escapes — a
  config can't read files outside the harness root (this also guards ship's
  re-verify, which re-runs the checks against the shipping bytes).

What is **not** hardened, by design: a hostile *config* author. Config-supplied
regexes (`anchor_pattern`, `require_anchor_if`, schema `*_patterns`) are run as
written; a pathological pattern can cause catastrophic backtracking (ReDoS), and
there is no clean stdlib-only way to time-bound a regex. **Don't run a harness
folder you got from an untrusted source.** If you add a feature that consumes a
new untrusted input, treat it like connector content above and add a test.

## Adding a verifier check
1. Add `engine/harness_verify/checks/<name>.py` exposing
   `run(cfg, output_text, base_dir, now) -> CheckResult`.
2. Register it in `checks/__init__.py`'s `CHECKS`.
3. Document it in `docs/ENGINE.md` (config shape + finding codes + which bucket).
4. Add tests covering OK / FIXABLE / ESCALATE, including a malformed-input case.

## Adding a role example
Pick a router bucket the existing examples under-cover and build a *runnable* harness
under `examples/<role>/`: `data/`, `harness.config.json`, `GOAL.md`, `EVAL.md`,
`CLAUDE.md`, a known-good `runs/` output, and at least one known-bad `fallback/` fixture.

**Bidirectional meta-verification is required** (the verifier must be tested too):
- known-good output → `exit 0`
- known-bad fixture (plant a realistic defect) → `exit 1` or `2`

If known-good ≠ 0 or known-bad = 0, the *config or engine* is wrong — fix it, not the
fixture. Add the run command + expected exits to the example's `README.md`.

## Style
Match the surrounding code: small focused functions, docstrings that say *why*,
bilingual (English first, 한국어 where it helps a non-coder). User-facing artifacts
(templates, examples, skill output) should be readable by a non-engineer.
