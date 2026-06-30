---
name: harness-pull
description: "Pull a fresh source snapshot for an office-harness from a live system (Notion, Gmail, Google Sheets/Drive, Slack, Jira/Linear, Calendar) into the harness's read-only data/ folder — the ONE network step in an otherwise deterministic harness. It normalizes the live source into the exact frozen schema the verifier expects, stamps an as_of date + sha256, and updates sources.json so the freshness/join gates, dashboard, and scheduler all keep working. Saves a reusable \"pull recipe\" the first time so every later cycle is one command instead of a manual CSV export. Use at the start of each cycle to refresh the snapshot. Triggers: \"/harness-pull\", \"pull this week's data\", \"refresh the source from Notion/Gmail/Slack/Sheets\", \"소스 가져와\", \"이번 주 데이터 당겨줘\"."
---

# /harness-pull — refresh the snapshot (the one network step)

The harness verifier reads **only local snapshots** — no network, no clock, no randomness — so every run is deterministic. This skill is the **single controlled exception**: it reaches a live system **once**, freezes the result into `data/` as a read-only snapshot with an `as_of` stamp, and hands back to the deterministic path. **Live → frozen, then locked.** After the pull, nothing downstream touches the network.

검증자는 로컬 스냅샷만 읽어 결정론을 지킨다. 이 스킬만이 유일하게 라이브 소스에 닿아 한 번 떠서 `data/`에 **읽기전용으로 동결**한다. 그 뒤로는 다시 결정론.

## Operating principles (shared with the other build steps)
- **Match the user's language** — write the pull summary and any questions in whatever language the user writes to you in (key terms glossed in English on first use), never a hardcoded default. But the snapshot's column names, the `sources.json` keys, and the `as_of`/`sha256` fields stay canonical English — the verifier matches on them.
- **Surface what you pulled** — render a summary inline (source · query · as_of · row count · anything dropped/flagged) AND send the snapshot file (SendUserFile). Don't just say "pulled it."
- **Ask, don't assume** — the first time, capture the exact source/connector/query/mapping with AskUserQuestion. A wrong source silently poisons every gate downstream.
- **End with the next move** — once the snapshot is frozen, point to `/harness-run` (or `/harness`).
- **Read-only after pull** — the agent never edits `data/`. The live fetch is the only non-deterministic act; never re-fetch mid-run.

## First time — capture the pull recipe (ask once, reuse forever)
Use AskUserQuestion to capture:
1. **Source + connector** — Notion database · Gmail search · Google Sheet/Drive file · Slack channel · Jira/Linear query · Calendar.
2. **The exact locator/query** — Notion data-source id, Gmail search string, Sheet id + range, Slack channel + date window, JQL/Linear filter. Capture the form the **search syntax** wants (e.g. Gmail `label:<name>`, not the MCP label-id) and whether it **paginates** — both silently corrupt the snapshot if wrong (Steps 1–2).
3. **Field mapping** — which live fields map to which columns/format the `harness.config.json` + `GOAL.md` already expect (the snapshot must match the schema the verifier was built against).

Persist this as a **`pull_recipe`** block in `sources.json` so later cycles never re-ask. This is what turns "export a CSV by hand every week" into one command.

## Steps (each cycle)
1. **Resolve the connector.** MCP tools are deferred in Claude Code — use **ToolSearch** to load the right one (e.g. `notion search`, `gmail search_threads`, `slack`, `google sheets`, `drive read_file_content`). If the needed connector isn't connected, tell the user which to add — **never fall back to inventing data.**
   - **Use the identifier the *search syntax* expects — not the connector's internal id.** They differ, and the wrong one fails **silently** (zero rows, no error). Confirmed live: Gmail's `label:` operator needs the label **name** (`label:newsletter`), **not** the MCP label-id (`label:Label_6583…` matches **0** threads). Likewise: Notion data-source id, Sheet id + A1 range, Slack channel id + window. **After the fetch, assert the result is non-empty** — an empty pull from a recurring source is a recipe bug to fix, never "no data" to freeze (Step 5's `min_rows ≥ 1` is the backstop).
2. **Fetch (the only network step).** Run the saved query against the connector. **Page to completeness** — most connectors cap a page (Gmail `page_size` + `nextPageToken`, Notion `start_cursor`, Slack cursor). Either page through the whole `as_of` window, **or**, if you deliberately cap, **record the cap** (`page`, `has_more`, page size) in the snapshot header *and* the manifest. Freezing page 1 as if it were the full window is a silent drop — forbidden (Step 3).
3. **Normalize to the frozen schema.** Map live fields → the exact columns/format the harness declares: a CSV for bucket A/C, or a markdown snapshot (a table, or **stable line anchors** for bucket-B citation). Drop nothing silently — if a required field is missing upstream, **ESCALATE** (don't fabricate or guess). **Escape any delimiter the format reserves** (a `|` inside a cell splits a markdown table and trips the column-count gate — replace it). **Faithfully-observed fields only** — never an invented "category"/sentiment column; that judgment is the downstream `/harness-run` job, not the frozen snapshot. **If you want column-level `schema` validation in Step 5, the snapshot must be markdown** — the engine's `schema` check parses markdown tables, not raw CSV.
4. **Stamp + manifest.** Write to `data/<name>` with an explicit **`as_of`** (the snapshot date — pass it in; the engine is forbidden from reading the clock). Compute its `sha256`. Update `sources.json`: `{path, sha256, role:"data", as_of, freshness_max_age_days, join_key?}`.
5. **Validate before handoff.** Dry-run the verifier against the new snapshot so a malformed/stale pull fails **here**, before it can poison a run:
   - **`freshness`** (any snapshot) — existence + `sha256` match + `as_of` within `freshness_max_age_days` (needs `--now`). Catches a stale or post-freeze-tampered snapshot.
   - **`schema`** validates a **markdown** snapshot only (headings · column count · per-cell regex). A **CSV** snapshot gets **no** column check from the engine — validate CSV structure via `freshness` + `join`, or render a markdown view of the table to schema-check it.
   - Give the snapshot table **`min_rows ≥ 1`** so an **empty pull** (e.g. a wrong connector identifier in Step 1) **fails the gate** instead of passing as "fresh but empty."
6. **Surface + next move.** Show the pull summary inline + send the snapshot; then: *"스냅샷 동결 완료 — `/harness-run` 으로 이번 주 결과물을 만드세요."*

## Honesty + determinism (non-negotiable)
- The snapshot certifies **"faithful to `<source>` at `<as_of>`"**, never "true about the business." Record provenance (connector + query + fetch time) so a green run can't be mistaken for ground truth about reality.
- **Live data keeps moving** (CRM edits, attribution lag, restated months). Use **as_of windows**: run at a fixed lag, or emit a **provisional** snapshot now and a **restated** one later showing the delta. **Never silently overwrite a prior `as_of` snapshot** — keep dated snapshots so a past run stays reproducible against the exact data it saw.
- If a number looks wrong, fix it **upstream and re-pull** — never hand-edit the frozen snapshot (that destroys the gate's meaning).

## Integration
- **Replaces the manual "drop your export into `data/`" step** in `HOWTO.md`: once the recipe is saved, each cycle is `/harness-pull → /harness-run`.
- Feeds **⑥ freshness + join-integrity** (via `sources.json`), the dashboard's per-source freshness badge, and **`/harness-schedule`**'s as_of-window-skip.
- The **`/harness`** conductor calls this at its "refresh the source" step whenever a recipe exists.

> Office analog of gstack's `/browse`: gstack reaches the live **web** for engineers; `/harness-pull` reaches the live **office systems** — then freezes them so the gates stay deterministic.
