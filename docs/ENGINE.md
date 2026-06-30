# Engine reference — `harness_verify`

A single stdlib-only Python package that runs the deterministic verifier from a
**declarative config** (`harness.config.json`). No bespoke Python per task; the
engine is vendored into each harness folder so it runs in CI and commits to your repo.

Deterministic by construction: reads only local snapshots, never the network, the
wall clock, or randomness (freshness uses an explicit `--now`).

## Run

```bash
python3 -m harness_verify <output.md> --config harness.config.json [--now YYYY-MM-DD] [--json]
```
In this repo, add `PYTHONPATH=<...>/engine`. Exit code is the verdict.

## Exit-code discipline (ESCALATE dominates)
| exit | level | meaning | loop policy |
|---|---|---|---|
| **0** | OK | every recomputable claim faithful to the snapshot | done (hard gate) |
| **1** | FIXABLE | single-source value/sign/citation miss | **the only thing the loop retries** |
| **2** | ESCALATE | missing/stale source, malformed schema, join fail, OOV, def-version drift, dead anchor | do NOT auto-retry → human |

## Config skeleton
```json
{
  "name": "...", "router_bucket": "A", "output": "runs/x.md",
  "checks": ["schema", "numeric_recompute"],
  "schema": { ... }, "numeric_recompute": { ... }
}
```
`checks` lists which menu items run; each must have a config section of the same name.

## The 7-check menu

### ① `numeric_recompute` — recompute + direction screen (bucket A)
Recomputes each metric from the source via a **safe arithmetic formula** over column
names, parses the claim table, compares within tolerance. Then screens prose: a
direction word contradicting the recomputed WoW sign (data fell, text says "up") → `DIRECTION-CONFLICT`.
```json
{"source": "data/m.csv", "key_column": "week", "current": "W26", "previous": "W25",
 "claim_table": {"heading": "Verification Table", "label_col": 0, "value_col": 1, "wow_col": 2},
 "tolerance": {"count": 5.0, "ratio": 0.15, "points": 0.15, "wow": 0.15},
 "direction_screen": true,
 "metrics": [{"label": "NPS", "formula": "(nps_promoters - nps_detractors) / nps_responses * 100",
              "kind": "points", "wow": "abs"}]}
```
- `kind` ∈ `count|ratio|points` (picks the value tolerance). `wow` ∈ `pct` (relative %), `pp`/`abs` (difference).
- Formulas allow only `+ - * / % **`, parentheses, numbers, and column names — no calls/attributes.
- Findings: `VALUE-MISS`, `DIRECTION-CONFLICT`, `ROW-MISSING`, `UNPARSEABLE` (FIXABLE); `CLAIM-TABLE-MISSING`, `KEY-MISSING`, `FORMULA-ERROR`, `SOURCE-ERROR` (ESCALATE).
- **`coverage_guards`** (optional) — conditional "if a recomputed snapshot signal crosses a threshold, a mandated warning must appear in a region." Each guard recomputes `formula` (optionally as a `wow` delta), tests `op`/`threshold`, and if triggered requires ≥1 token from `require_any` in `region` (`headline` = text above the first level-2 heading) — else `COVERAGE-GUARD` (FIXABLE). Lets you back a learned rule ("detractors surge ≥20% WoW ⇒ headline must warn") with a code guard, not memory alone.
```json
{"coverage_guards": [{"label": "detractor-surge → headline warning", "formula": "nps_detractors",
   "wow": "pct", "op": ">=", "threshold": 20, "region": "headline",
   "require_any": ["비추천", "detractor", "NPS"]}]}
```

### ② `citation` — citation-span traceability (bucket B)
Proves a claim's load-bearing tokens exist verbatim at the cited span. Anchors like
`[src: file#L2-L7]`. `DEAD-ANCHOR`/`BAD-ANCHOR` (ESCALATE); `SUBSTRING-MISS`,
`UNANCHORED` (FIXABLE).
```json
{"snapshots": ["data/notes.md"], "min_verbatim": 12, "exclude_heading": "Verification Table"}
```

### ③ `coverage` — coverage gate (bucket B/C)
Required item set = a **declarative filter** over the source; each key must appear in
the output. `UNCOVERED` (FIXABLE); `FIELD-MISSING`/`SOURCE-ERROR` (ESCALATE).
```json
{"source": "data/issues.csv", "key_field": "id",
 "filters": [{"field": "status", "op": "!=", "value": "Done"},
             {"field": "priority", "op": "==", "value": "High"}],
 "exclude_heading": "Coverage map"}
```
ops: `== != > < >= <= in not_in` (AND-ed). `exclude_heading` (optional) scopes the
key search to the body **before** that heading, so a report can't satisfy the gate
with its own self-attested coverage table (e.g. a fraudulent `| T2 | yes |`) while
omitting the key from the substance.

### ④ `schema` — schema/format guard (all buckets)
Structural contract: required headings, table column count, row cardinality, required
row labels, optional per-column cell regex (structural → ESCALATE: `HEADING-MISSING`,
`TABLE-MISSING`, `COLUMN-COUNT`, `ROW-CARDINALITY`, `LABEL-MISSING`, `CELL-FORMAT`),
**plus document-level prose rules** — `forbidden_patterns` (must NOT appear, e.g. em-dash /
emoji / AI-slop) and `required_patterns` (must appear ≥ `min_count`, e.g. numbered
paragraphs). Prose-format violations are **FIXABLE** (`FORBIDDEN`, `MISSING-REQUIRED`) —
the agent removes the slop / adds the structure and retries.
```json
{"required_headings": ["Verification Table"],
 "tables": [{"heading": "Verification Table", "columns": 3, "min_rows": 6, "max_rows": 6,
             "label_col": 0, "required_labels": ["DAU", "NPS"]}],
 "forbidden_patterns": [{"pattern": "[—–]", "label": "em/en dash"},
                        {"pattern": "[☀-➿🀀-🯿]", "label": "emoji"}],
 "required_patterns": [{"pattern": "^\\s*\\d+\\.\\s", "label": "numbered paragraph", "min_count": 3}]}
```

### ⑤ `membership` — set-membership & definition-version (bucket C)
(A) category values must come from a signed closed vocabulary (`OOV` ESCALATE).
(B) the `defs.json` of formulas/weights/mappings must match a signed sha256
(`DEF-VERSION-MISMATCH` ESCALATE) — stamps `def_version`.
(C) **`disclosed_definitions`** — closes the definition-**laundering** gap: a report can keep
the `defs.json` file byte-identical (so (B) passes) yet disclose/use a *tampered* value in
its prose while claiming the same version. Each entry loads a signed `mapping` and asserts every
value the report discloses next to a key matches the signed value (`DEF-VALUE-TAMPER` ESCALATE);
undisclosed keys are skipped. Truth comes from the signed file, so it generalizes to any key.
```json
{"vocabularies": [{"heading": "Pipeline", "col": 1, "allowed": ["Open", "Won", "Lost"]}],
 "definition_version": {"defs_file": "defs.json", "expected_sha256": "<hash>", "version": "v1"},
 "disclosed_definitions": [{"defs_file": "defs.json", "mapping": "stage_weights",
                            "tolerance": 0.001, "label": "stage weight"}]}
```

### ⑥ `freshness` — freshness & join-integrity (multi-source)
Existence + optional sha256 + staleness (only with `--now`) + join cardinality
(`1:1` / `1:N` / `N:1`; an unknown label escalates). `SOURCE-MISSING`, `HASH-MISMATCH`,
`STALE`, `JOIN-*`, `MANIFEST-ERROR` (all ESCALATE). Sources/joins may be inline, or in a
`sources.json` **manifest** referenced via `"manifest"` (merged with inline).
```json
{"manifest": "sources.json",
 "sources": [{"path": "data/a.csv", "role": "data", "as_of": "2026-06-25", "freshness_max_age_days": 7}],
 "joins": [{"left": "data/a.csv", "right": "data/b.csv", "key": "id", "cardinality": "1:1"}]}
```

### ⑦ `numeric_closure` — derived-view numeric closure (multi-surface)
A declared **derived view** (board rollup, deck slide, exec snapshot) may RESTATE numbers from
the verified region but must not INTRODUCE new ones: every *figure* (currency / percent /
magnitude) under a `sections` heading must reconcile within tolerance to a verified table cell,
a table **column sum** (`allow_column_sums`), or an explicit `allow` constant — else
`UNRECONCILED-FIGURE` (FIXABLE: a fabricated orphan). Bare integers (slide numbers, "Q3") are
ignored, and a report with no declared section trips nothing (no false positive on a plain
deliverable). Closes the gap `citation` can't: it tells a table-reconciling number from a
fabricated one, where span-traceability would false-flag legitimate unanchored prose.
```json
{"sections": ["Forecast & coverage (board view)"],
 "allowed_tables": [{"heading": "Pipeline by stage"}],
 "allow_column_sums": true, "allow": [], "tolerance": {"rel": 0.005, "abs": 0.05}}
```

## Provenance
Every claim a check touches is tagged `recomputed` / `copied` / `definition_dependent`
and summarized, so **exit 0 never reads as "all claims verified."**

## `--json` (for `/harness-run` → `runs/<id>.json`)
Emits `{output, config, now, exit, severity, provenance, sources, checks:[{check, severity, audit, findings}], findings}`.
`sources` is `[{path, as_of, role, fresh}]` derived from the `freshness` manifest (each `fresh` unless a freshness finding flagged it); it is `[]` when no freshness manifest is configured — the dashboard then shows freshness as `—` rather than a false green. The run record adds the loop/eval/verdict fields (see `/harness-run`).

## Control plane — `harness_control`

A sibling stdlib-only package (also vendored by `/harness-init`) that makes the
loop's gate decisions reproducible. The model orchestrates; these run the same way every time.

### `runs/<id>.json` — the run record
Written by `/harness-run` via `runrecord.build(...)` + `write(...)`. The dashboard reads **only** these.
```json
{
  "run_id": "2026-W26", "role_type": "pm-metrics", "contract_version": "v1",
  "definition_version": "v1", "output_sha256": "<sha256 of the deliverable — /harness-ship identity bind>",
  "sources": [{"path": "...", "as_of": "...", "fresh": true}],
  "verifier_exit": 0, "provenance_summary": {"recomputed": 6, "copied": 0, "definition_dependent": 0},
  "verifier_findings": [{"check": "...", "code": "...", "locus": "...", "severity": "FIXABLE"}],
  "eval": {"axes": {"...": 2}, "total": 7, "max": 8, "cutoff": 6, "honesty_floor_met": true, "max_axis_spread": 1},
  "verdict": "CONVERGED|CAPPED|ESCALATE|AWAITING_HUMAN", "verdict_reason": "...", "stop_class": "...",
  "loop_count": 2, "loops_cap": 6, "checkpoint": {"required": false}, "timestamp": "..."
}
```
> `verifier_findings` records the mistakes the loop had to fix (not just the final clean state) so `/harness-learn` can mine recurrence.

### `runrecord.compute_verdict(...)` — typed verdict
Inputs: `verifier_exit`, `eval_gate`, `no_new_findings`, `budget_exhausted`, `checkpoint_required`, `checkpoint_decision`. **Only CONVERGED is done**; the human checkpoint can only block, never upgrade. Color is driven by this verdict, never by `verifier_exit`.

### `panel.aggregate(scores, cutoff=, honesty_axis=, honesty_floor=, spread_escalate=)`
Per-axis **median**, total = sum of medians, `max_axis_spread`, `gate` ∈ pass/reject/inconclusive. Honesty is a binding hard floor; any axis spread ≥ 2 → inconclusive. No auto-retry of prose.

### `checkpoint.status(run_dir, required=, now=, sla_days=)`
Reads `CHECKPOINT_REQUEST.json` / `CHECKPOINT_SIGNOFF.json` (the agent may write the request, **never** the signoff). Returns `not-required | missing-request | awaiting-human | approved | revise | reject | invalid-signoff | checkpoint-timeout` with a `blocking` flag.

### Dashboard + run-mining + schedule (CLI)
```bash
python3 -m harness_control.dashboard runs/ -o dashboard.html --title "<name>"   # verdict-driven HTML
python3 -m harness_control.learn runs/ --k 3 [--role <type>] [--json]           # K≥3 recurring mistakes
python3 -m harness_control.schedule runs/ --as-of YYYY-MM-DD                     # exit 0=run, 1=skip (as_of-window)
```

### `ship` — the gated last mile (verified → shareable)
Packages a **CONVERGED** deliverable into a self-contained `.html` (print-ready, with a
provenance cover), an RFC-5322 `.eml` **draft** (never sent), and a `ship-manifest.json`
audit record. **Both gates are re-established at ship time:** the run record's verdict must
be CONVERGED (ship consumes the finalized verdict — it never adjudicates the checkpoint), and
with `--config` the verifier is re-run against the *exact bytes shipping* (a doc edited after
sign-off → BLOCKED). If the record carries an `output_sha256`, the artifact must match it
(identity bind). Deterministic: `--now` stamps, fixed MIME boundaries, no clock/randomness —
re-shipping the same inputs is byte-identical.
```bash
python3 -m harness_control.ship runs/<id>.md --run runs/<id>.json \
    --config harness.config.json --now YYYY-MM-DD [--to ..] [--from ..] [--title ..] [--pdf ..] [--json]
```
Exit: **0** shipped · **1** BLOCKED-fixable (re-verify still fixable → re-run the loop) ·
**2** BLOCKED-escalate (verdict not CONVERGED / identity mismatch / can't re-verify; `--trust-run`
ships on the record's word and records `reverified:false`). PDF rendering is intentionally
**out of the engine** (a renderer is non-deterministic) — `/harness-ship` converts the `.html`
and passes it back via `--pdf` to embed in the draft. Writes nothing when blocked.

## The escape hatch
If a needed check genuinely can't be expressed in config, add a small custom check —
flagged `custom-check (unaudited)` on the dashboard. Prefer config; the whole point is
that the gate is readable and reusable by a non-coder.
