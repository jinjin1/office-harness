"""⑦ Derived-view numeric closure.

A "derived view" (board rollup, deck summary, exec snapshot) may RESTATE numbers
from the verified region but must not INTRODUCE new ones. Every figure in a
declared derived section must reconcile (within tolerance) to a verified table
cell, a declared table column sum, or an explicitly allowed constant — otherwise
it is a fabricated orphan (FIXABLE: the agent removes or sources it).

A report with no derived section trips nothing, so this never regresses a plain
deliverable. Only *figures* (currency / percent / magnitude) are scanned; bare
integers (slide numbers, "Q3", a def_version) are ignored to avoid false
positives on incidental digits.

config:
  numeric_closure: {
    "sections": ["Forecast & coverage (board view)"],    # declared derived views (heading substring, case-insensitive)
    "allowed_tables": [{"heading": "Pipeline by stage"}], # verified tables whose cells reconcile (default: first table)
    "allow_column_sums": true,                            # also allow each allowed table's per-column total
    "allow": [],                                          # explicit allowed constants
    "tolerance": {"rel": 0.005, "abs": 0.05}
  }

Findings: UNRECONCILED-FIGURE (FIXABLE). An absent section is skipped (no finding).
"""
from __future__ import annotations

import re

from ..sources import find_heading, parse_markdown_table, to_number
from .base import FIXABLE, CheckResult, Finding

# A "figure" = currency / percent / magnitude-suffixed number — NOT a bare integer.
_FIGURE_RE = re.compile(
    r"""(?xi)
    (?:
        \$\s?\d[\d,]*(?:\.\d+)?\s*[kmbt]?      # $372,000   $1.11M
      | \d[\d,]*(?:\.\d+)?\s*%                  # 62%   9.2%
      | \d[\d,]*(?:\.\d+)?\s*[kmbt]\b           # 600k   1.2M (bare magnitude)
    )
    """
)


def _section_body(text: str, heading: str):
    """Body of the section whose heading contains ``heading`` (case-insensitive),
    bounded by the next markdown heading or EOF. None if the heading is absent."""
    start = find_heading(text, heading)
    if start is None:
        return None
    rest = text[start:]
    nxt = re.search(r"^#{1,6}\s", rest, re.MULTILINE)
    return rest[: nxt.start()] if nxt else rest


def _figures(segment: str):
    out = []
    for m in _FIGURE_RE.finditer(segment):
        val = to_number(m.group(0))
        if val is not None:
            out.append((m.group(0).strip(), val))
    return out


def _allowed_values(text, allowed_tables, allow_column_sums, allow):
    vals = set(float(a) for a in (allow or []))
    headings = [t.get("heading") for t in allowed_tables] if allowed_tables else [None]
    for heading in headings:
        cols = {}
        for row in parse_markdown_table(text, heading):
            for ci, cell in enumerate(row):
                v = to_number(cell)
                if v is not None:
                    vals.add(v)
                    cols.setdefault(ci, []).append(v)
        if allow_column_sums:
            for series in cols.values():
                vals.add(round(sum(series), 6))
    return vals


def _matches(value, allowed, rel, abs_):
    return any(abs(value - a) <= max(abs_, rel * abs(a)) for a in allowed)


def run(section: dict, output_text: str, base_dir=None, now=None) -> CheckResult:
    res = CheckResult(check="numeric_closure")
    sections = section.get("sections") or []
    tol = section.get("tolerance") or {}
    rel, abs_ = float(tol.get("rel", 0.005)), float(tol.get("abs", 0.05))
    allowed = _allowed_values(
        output_text,
        section.get("allowed_tables"),
        bool(section.get("allow_column_sums", False)),
        section.get("allow"),
    )

    scanned = 0
    for heading in sections:
        body = _section_body(output_text, heading)
        if body is None:
            res.audit.append(f"  derived section '{heading}': absent → skip")
            continue
        scanned += 1
        figs = _figures(body)
        bad = [(t, v) for (t, v) in figs if not _matches(v, allowed, rel, abs_)]
        res.audit.append(
            f"  derived section '{heading}': {len(figs)} figures, "
            f"{len(figs) - len(bad)} reconciled, {len(bad)} unreconciled")
        for tok, val in bad:
            res.definition_dependent += 1
            res.add(Finding(
                "numeric_closure", FIXABLE, "UNRECONCILED-FIGURE",
                f"figure {tok!r} (value {val:g}) in derived view '{heading}' "
                f"reconciles to no verified table cell, column sum, or allowed "
                f"constant — fabricated orphan or must be sourced.",
                locus=heading))
    if not sections:
        res.audit.append("  (no derived sections declared)")
    res.audit.append(
        f"  CLOSURE_AUDIT: {scanned} section(s) scanned, "
        f"{len(allowed)} allowed values")
    return res
