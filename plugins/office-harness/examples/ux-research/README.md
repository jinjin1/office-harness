# Example: ux-research (interview synthesis)

A runnable **bucket B** harness — value = prose faithful to a source. Exercises the
verifier checks pm-metrics can't: **② citation-span traceability + ③ coverage + ④ schema**.

## Files
| File | Role |
|---|---|
| `data/interviews.md` | source snapshot — line-numbered interview notes (anchor targets) |
| `data/themes.csv` | coverage source — themes with priority |
| `harness.config.json` | checks: `schema`, `coverage`, `citation` |
| `runs/2026-06-synthesis.md` | **known-good** synthesis → exit **0** |
| `fallback/2026-06-synthesis-bad.md` | **known-bad** → exit **1** |

## Run
```bash
cd plugins/office-harness/examples/ux-research
PYTHONPATH=../../engine python3 -m harness_verify runs/2026-06-synthesis.md --config harness.config.json
```

## What the checks prove
- **citation** — every fact claim carries `[src: data/interviews.md#Lx-Ly]`, and the
  verifier confirms a ≥12-char verbatim slice of the claim physically exists at that
  span. It can't judge *truth*, but it kills fabricated quotes and dead anchors.
- **coverage** — the high-priority themes (`priority == High` → T1, T2, T3) must each
  appear; dropping one is a deterministic miss, not a matter of taste.
- The **known-bad** fixture plants exactly three defects → exit 1:
  `coverage/UNCOVERED` (mobile theme T3 dropped), `citation/SUBSTRING-MISS` (claim
  anchored to the wrong line), `citation/UNANCHORED` (an all-caps claim with no anchor).
