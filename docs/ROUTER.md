# Router — classify the task before you harness it

The first and most honest step. Most office work is a *mix*, so tag each
sentence/number of the deliverable, not the task as a whole.

**Litmus:** *"Can a script decide yes/no without a human?"*

| Bucket | Value is… | Examples | Verifier checks | Evaluator |
|---|---|---|---|---|
| **A** full-recompute | numbers recomputable from the source | metrics review, budget actuals | ① numeric_recompute + ④ schema (+ ⑥ freshness) | rubric, clear cutoff |
| **B** source-traceable | prose faithful to a source | research synthesis, ticket digest, competitor brief | ② citation + ③ coverage + ④ schema | reference-anchored + honesty floor |
| **C** set/definition | classification within a signed set/definition | pipeline (weights), SLA on-time, OKR status, hiring funnel | ⑤ membership/def-version + ① partial + ⑥ join | disclosed-basis honesty binding |
| **D** pure judgment | taste no recompute can catch | strategy direction, forecast call, messaging tone | ④ schema only (shape) | **rubric IS the metric**; low loop count |

## Three rules

1. **Tag each piece.** A metric table cell is A; the "why" behind it is often D; the
   "risks we should have covered" list is B/C. Apply each bucket's pattern to its piece.
2. **Pull everything you can down to A.** Recompute whatever is recomputable — but a
   number whose size depends on method/definition (forecast, runway, status, weighted
   win-rate) is **never a silent A**: verifier WARN + the evaluator's honesty axis
   requires its basis be disclosed.
3. **Be honest about weak candidates.** A mostly-D task has almost no deterministic
   gate — the harness mainly stops it from *pretending* to be verified. Say so. Start
   with tasks that have real A/B/C content.

## Two reusable rules worth memorizing
- *"If the set of things a report must address can be expressed as a filter over the
  source, that's not a rubric hope — it's a verifier check."* → coverage (③).
- *"Describing a falling metric as rising/green/stable is not taste — it's a
  deterministic defect."* → direction-contradiction screen in numeric_recompute (①).

> The verifier certifies **"faithful to this snapshot,"** not **"true about the
> business."** Classify accordingly, make deterministic whatever you can, and gate the
> rest with a reference-anchored rubric + human checkpoints.
