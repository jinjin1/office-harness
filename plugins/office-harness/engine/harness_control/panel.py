"""Panel-of-N evaluator aggregation (deterministic).

The judging itself is done by N independent agents (see /harness-eval); this
module turns their score objects into a verdict the same way every time:
per-axis median, total = sum of medians, max axis spread, and a gate.

- soft-gate, no auto-retry: below-cutoff does NOT loop (prose re-roll = reward
  hacking) → reject → escalate.
- variance escalation: any axis with spread ≥ 2 (a 0 and a 2 coexist) →
  INCONCLUSIVE → human escalate.
- honesty is a binding hard floor: if the honesty axis median < its required
  level, the result is reject regardless of total.

패널 채점은 에이전트가, 집계는 결정론으로. median으로 게이트한다(단일 roll 금지).
"""

from __future__ import annotations


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0
    mid = n // 2
    if n % 2:
        return s[mid]
    return (s[mid - 1] + s[mid]) / 2


def aggregate(scores, *, cutoff, axes=None, honesty_axis="honesty",
              honesty_floor=2, spread_escalate=2):
    """Aggregate N judge score dicts into a gated panel result.

    ``scores``: list of dicts shaped like
        {"breakdown": {"<axis>": 0..2, ...}, "honesty_floor_met": bool?}
    Returns a dict with per-axis medians, total, max_axis_spread, gate.
    """
    if not scores:
        return {"gate": "inconclusive", "reason": "no panel scores",
                "panel_scores": [], "axis_medians": {}, "total": 0,
                "max_axis_spread": None, "honesty_floor_met": False}

    breakdowns = [s.get("breakdown", {}) for s in scores]
    if axes is None:
        axes = sorted({a for b in breakdowns for a in b})

    axis_medians, axis_spread = {}, {}
    for axis in axes:
        vals = [b[axis] for b in breakdowns if axis in b]
        if not vals:
            continue
        axis_medians[axis] = _median(vals)
        axis_spread[axis] = max(vals) - min(vals)

    total = sum(axis_medians.values())
    max_spread = max(axis_spread.values()) if axis_spread else 0
    honesty_med = axis_medians.get(honesty_axis)
    honesty_required = honesty_axis is not None
    honesty_ok = honesty_med is not None and honesty_med >= honesty_floor

    if max_spread >= spread_escalate:
        gate, reason = "inconclusive", f"axis spread {max_spread} ≥ {spread_escalate}"
    elif honesty_required and not honesty_ok:
        # binding hard floor — an ABSENT honesty axis cannot silently pass it
        gate = "reject"
        reason = (f"honesty axis {honesty_axis!r} absent (hard floor not scored)"
                  if honesty_med is None
                  else f"honesty median {honesty_med} < floor {honesty_floor}")
    elif total >= cutoff:
        gate, reason = "pass", f"total {total} ≥ cutoff {cutoff}"
    else:
        gate, reason = "reject", f"total {total} < cutoff {cutoff}"

    return {
        "gate": gate, "reason": reason,
        "panel_scores": scores,
        "axis_medians": axis_medians,
        "axis_spread": axis_spread,
        "total": total, "max": 2 * len(axis_medians), "cutoff": cutoff,
        "max_axis_spread": max_spread,
        "honesty_floor_met": honesty_ok,
    }
