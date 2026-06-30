# office-harness

**Hand a recurring office task to an AI agent and actually trust the result. The agent never gets to decide that its own work is "done."**

Talk to Claude Code about something you do on a schedule: a weekly metrics
review, a ticket digest, a stakeholder update. Over a few turns it builds a
small **harness** around that task. After that, an agent can do the work each
cycle, and whether the result is *actually* finished is decided by two
independent gates, not by the agent claiming so.

The discipline that lets engineers trust autonomous agents (verify loops,
evaluation gates, CI-style checks) has always lived inside engineering tools
that assume you can read and write code. **office-harness brings that same rigor
to people who don't code.** Every gate is readable config and plain-language
steps; there is no custom Python to write.

```mermaid
flowchart TD
    Task["📋 Describe a recurring task<br/>weekly metrics · ticket digest · status update"]
    Task --> Build["🔧 Build the harness once<br/>goal · sources · verifier · rubric"]
    Build --> Run["🤖 Agent writes the deliverable"]
    Run --> G1["⚙️ Verifier<br/>deterministic, code-free checks"]
    Run --> G2["🧑‍⚖️ Evaluator<br/>a separate agent scores your rubric"]
    G1 --> V{Verdict}
    G2 --> V
    V -->|CONVERGED| Done["✅ Done · ready to ship"]
    V -->|fixable| Run
    V -->|needs a human| Human["🙋 Escalates to you"]
```

## How it works

After the agent writes a deliverable, two gates check it before it can count as done:

- **The verifier** is a deterministic, code-free gate driven by a config file. It
  recomputes numbers straight from the source, confirms every quote traces back
  to a real line in a real document, and checks the format. Same input, same
  verdict, every time.
- **The evaluator** is a *separate* agent that scores the things a checker can't
  measure (clarity, judgment, usefulness) against a rubric you wrote and calibrated.

Only when **both** gates pass does a run reach **CONVERGED**, the one verdict
that means "ready to ship." Anything short of that loops for another attempt,
escalates to you, or waits for your sign-off.

> **The honest part:** the verifier only ever certifies *"faithful to this
> snapshot of the data,"* never *"true about the business."* That distinction
> is the whole point of the tool, so it's shown on every run, not buried.

## What's in a harness

| # | Element | What it is |
|---|---|---|
| 1 | **GOAL.md** | The task written as a contract: the finished state, what can be machine-checked, the budget, and the two gates. |
| 2 | **Verifier config + engine** | The deterministic gate, written as config rather than code. One audited engine runs a menu of 7 checks. |
| 3 | **Sources** | Your source of truth, snapshotted and read-only, so every run is checked against the same data. |
| 4 | **EVAL.md** | A rubric for the judgment a checker can't reach, scored by a *different* agent. |
| 5 | **The loop + verdict** | The agent retries until it converges, then reports one of four verdicts. Only CONVERGED means done. |
| 6 | **CLAUDE.md** | Rules the harness learns from past runs, promoted only with a matching code check, not memory alone. |

## Is your task a good fit?

Not every task can be verified the same way, and office-harness is upfront about
it. When you set one up, it sorts into one of four buckets:

- **A: Recompute from data.** Numbers pulled from a spreadsheet or table.
  *Strongest:* a fully deterministic gate.
- **B: Source-traceable prose.** A summary where every claim should trace back
  to a source. Gated by citations and coverage.
- **C: Classification.** Tagging or bucketing items by a defined rule. Gated by
  an approved vocabulary and a locked definition version.
- **D: Pure judgment.** Taste, tone, framing. Only the *format* can be gated. A
  mostly-D task is a **weak** candidate. Here the harness mainly keeps the agent
  from *pretending* it was verified.

## Install

```bash
# add the marketplace, then install the plugin
/plugin marketplace add https://github.com/jinjin1/office-harness
/plugin install office-harness
```

Working locally? Point it at your clone instead:
`/plugin marketplace add /path/to/office-harness`

## Two ways to use it

Pick by how much you want to drive.

**🚪 Door 1: `/harness` (guided).** One conversation, start to finish. You
describe the task; it runs every step for you and pauses **only** for real
decisions: *Is this a good task to automate? What's the cutoff? Is the output
irreversible?* Nothing to memorize. **Best for your first harness, and for
non-engineers.**

**🚪 Door 2: the individual skills.** When you know exactly which step you want
to (re)do, call it directly. Same two gates, every step addressable:

| Skill | What it does |
|---|---|
| `/harness` | Door 1: builds and runs the whole harness in one conversation |
| `/harness-init` | Interview you, sort the task into A/B/C/D, scaffold the folder |
| `/harness-goal` | Write the GOAL.md contract |
| `/harness-pull` | Refresh the data snapshot from a live system (Notion / Gmail / Sheets / Slack); the one network step |
| `/harness-verify` | Fill in the verifier config and run the engine |
| `/harness-eval` | Write and calibrate the rubric |
| `/harness-run` | Produce the deliverable and loop to a verdict |
| `/harness-ship` | Package a finished deliverable as a PDF/HTML + email **draft** (re-checks at the door, never auto-sends) |
| `/harness-dashboard` | Render an HTML dashboard of past runs |
| `/harness-learn` | Mine past runs for recurring mistakes and promote guarded rules |
| `/harness-schedule` | Run on a cadence (cron) |

Both doors lead to the same two gates. **"Done" is always both gates passing,
never the agent's say-so.**

> Everything happens **in your language**: your replies and the artifacts come
> out in whatever language you talk to Claude in, with key technical terms
> glossed in English so the gates stay unambiguous. Config keys, file names, and
> verdict strings are never translated.

## Examples

Three complete, runnable reference harnesses, one per bucket. Each is tested so a
known-good run passes and a known-bad run fails:

| Example | Bucket | What its verifier proves |
|---|---|---|
| [`pm-metrics`](plugins/office-harness/examples/pm-metrics/) | A | Recompute numbers from the source + a direction check, plus schema |
| [`ux-research`](plugins/office-harness/examples/ux-research/) | B | Every quote traces to a source + coverage, plus schema |
| [`sales-pipeline`](plugins/office-harness/examples/sales-pipeline/) | C | Values come from an approved vocabulary + a locked definition version, plus schema |

## The verifier engine

One small Python engine with **no third-party dependencies**. It's copied into
each harness folder, so it runs in CI and lives in your repo. You pick from a
7-check menu:

`numeric_recompute` · `numeric_closure` · `citation` · `coverage` · `schema` · `membership` · `freshness`

Three exit codes drive the loop: **0** clean · **1** fixable (the loop retries) ·
**2** escalate (a human is needed). Full reference: [docs/ENGINE.md](docs/ENGINE.md).

```bash
# run an example, then the engine's own tests
cd plugins/office-harness/examples/pm-metrics
PYTHONPATH=../../engine python3 -m harness_verify runs/2026-W26.md --config harness.config.json
PYTHONPATH=../../engine python3 -m unittest discover -s ../../engine/tests
```

## Status

Working end-to-end: **11 skills**, a **7-check verifier engine (77 tests
passing)**, the typed-verdict control plane (dashboard, run-mining, scheduling,
gated ship), and three runnable reference harnesses, one per bucket. Publishing
to a plugin marketplace is the remaining step before a public release.

## License

MIT. See [LICENSE](LICENSE).
