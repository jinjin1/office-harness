"""[1] Numeric recompute + direction-contradiction screen (구간 A 필수).

Recomputes every metric from the source snapshot using the declared formula,
parses the output's claim table, and compares within tolerance. Then screens
the prose: if the recomputed week-over-week SIGN disagrees with the direction
word used in the text (data fell, prose says "rose"), that is a deterministic
defect — not taste — and is flagged FIXABLE.

출력의 숫자는 *주장*일 뿐이다. 진실은 출처에서 다시 계산한다. 부호와 방향어가
어긋나면(하락인데 "상승") 기계적으로 잡는다.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..formula import FormulaError, evaluate
from ..sources import (load_csv_rows, parse_markdown_table, resolve_source,
                       split_sentences, to_number)
from .base import ESCALATE, FIXABLE, CheckResult, Finding

_TOL_DEFAULT = {"count": 5.0, "ratio": 0.15, "points": 0.15, "wow": 0.15}

POSITIVE_WORDS = {
    "상승", "증가", "성장", "개선", "견조", "양호", "호조", "반등", "회복", "급증",
    "up", "grew", "grow", "rose", "rise", "increase", "increased", "improved",
    "growth", "gain", "gained", "higher", "surge", "surged",
}
NEGATIVE_WORDS = {
    "하락", "감소", "악화", "둔화", "부진", "급감", "위축", "후퇴", "둔",
    "down", "fell", "fall", "drop", "dropped", "decline", "declined",
    "decrease", "decreased", "lower", "slump", "worsened", "shrank",
}
NEGATION_TOKENS = {"않", "아니", "없", "못", "not", "no", "n't", "without"}

_DIRECTION_THRESHOLD = 0.1  # |WoW| below this is treated as flat → no screen


def _word_present(word, low_segment):
    """Match a direction/negation word. ASCII (English) words match on word
    boundaries so 'up' does not fire inside 'support'/'setup' and 'no' does not
    fire inside 'notable'; non-ASCII (Korean) words use substring (no reliable
    word boundaries between morphemes)."""
    if word.isascii():
        return re.search(rf"\b{re.escape(word)}\b", low_segment) is not None
    return word in low_segment


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="numeric_recompute")
    tol = {**_TOL_DEFAULT, **cfg.get("tolerance", {})}

    # --- recompute truth from the snapshot --------------------------------- #
    key_col = cfg.get("key_column")
    cur_key, prev_key = cfg["current"], cfg["previous"]
    try:
        source = resolve_source(base_dir, cfg["source"])
        _, index = load_csv_rows(source, key_col)
    except Exception as exc:  # SourceError or csv issues → can't run
        result.add(Finding("numeric_recompute", ESCALATE, "SOURCE-ERROR", str(exc)))
        return result
    for key in (cur_key, prev_key):
        if key not in index:
            result.add(Finding(
                "numeric_recompute", ESCALATE, "KEY-MISSING",
                f"row {key!r} (key_column={key_col!r}) not in {source.name}"))
            return result

    truth = {}
    for metric in cfg["metrics"]:
        label, formula = metric["label"], metric["formula"]
        try:
            cur = evaluate(formula, index[cur_key])
            prev = evaluate(formula, index[prev_key])
        except FormulaError as exc:
            result.add(Finding(
                "numeric_recompute", ESCALATE, "FORMULA-ERROR", str(exc), label))
            return result
        if metric.get("wow") == "pct":
            if prev == 0:
                result.add(Finding(
                    "numeric_recompute", ESCALATE, "ZERO-BASELINE",
                    f"{label}: previous-period value is 0, cannot compute a "
                    f"percent WoW (use wow='abs' or fix the baseline)", label))
                return result
            wow = (cur - prev) / prev * 100
        else:
            wow = cur - prev
        truth[label] = {"value": cur, "wow": wow, "metric": metric}
        result.recomputed += 1

    # --- parse the output's claim table ------------------------------------ #
    ct = cfg["claim_table"]
    rows = parse_markdown_table(output_text, ct.get("heading"))
    if not rows:
        result.add(Finding(
            "numeric_recompute", ESCALATE, "CLAIM-TABLE-MISSING",
            f"could not find/parse table under heading {ct.get('heading')!r} "
            f"→ output is unverifiable"))
        return result
    label_col, value_col, wow_col = ct.get("label_col", 0), ct.get("value_col", 1), ct.get("wow_col", 2)
    claimed = {}
    for cells in rows:
        if len(cells) <= max(label_col, value_col, wow_col):
            continue
        claimed[cells[label_col]] = {
            "value": to_number(cells[value_col]),
            "wow": to_number(cells[wow_col]),
        }

    # --- compare ----------------------------------------------------------- #
    for label, t in truth.items():
        kind = t["metric"].get("kind", "count")
        result.audit.append(
            f"  {label}: value≈{t['value']:.2f}  WoW≈{t['wow']:+.2f}")
        if label not in claimed:
            result.add(Finding(
                "numeric_recompute", FIXABLE, "ROW-MISSING",
                f"metric {label!r} absent from claim table", label))
            continue
        for field, ftol in (("value", tol.get(kind, 0.15)), ("wow", tol["wow"])):
            got, exp = claimed[label][field], t[field]
            if got is None:
                result.add(Finding(
                    "numeric_recompute", FIXABLE, "UNPARSEABLE",
                    f"{label} {field}: could not read a number from the cell", label))
                continue
            if abs(got - exp) > ftol:
                result.add(Finding(
                    "numeric_recompute", FIXABLE, "VALUE-MISS",
                    f"{label} {field}: claimed {got:g}, recomputed {exp:.2f} "
                    f"(tol ±{ftol:g})", label))

    # --- direction-contradiction screen ----------------------------------- #
    if cfg.get("direction_screen", True):
        _direction_screen(truth, output_text, ct.get("heading"), result)

    # --- conditional coverage guards (omission gate) ----------------------- #
    # Declarative "if a recomputed snapshot quantity crosses a threshold, a
    # mandated warning MUST appear in a named region" rule. Catches OMISSION
    # (the prose is silent / neutral, so direction_screen never fires) of a
    # must-cover signal derivable from the snapshot — e.g. a learned rule like
    # "detractors surge ≥20% WoW ⇒ raise an NPS warning in the headline".
    for guard in cfg.get("coverage_guards", []):
        _coverage_guard(guard, index, cur_key, prev_key, output_text, result)

    return result


def _coverage_guard(guard, index, cur_key, prev_key, output_text, result):
    """If a recomputed quantity meets the condition, require a warning token in
    a region of the output. Fully config-driven (no hardcoded labels/strings):
      formula            — safe arithmetic over snapshot columns
      wow                — 'pct' | 'abs' | 'value' (default 'pct')
      op, threshold      — condition on the computed quantity (>= > <= < == !=)
      region             — 'headline' (text above the first level-2 '##'
                              heading: the title + lede block) or 'document'
                              (whole output). Default 'document'.
      require_any        — list of tokens; ≥1 must appear in the region
      label              — human label for the finding
    """
    formula = guard["formula"]
    mode = guard.get("wow", "pct")
    try:
        cur = evaluate(formula, index[cur_key])
        prev = evaluate(formula, index[prev_key])
    except FormulaError as exc:
        result.add(Finding("numeric_recompute", ESCALATE, "FORMULA-ERROR",
                           str(exc), guard.get("label", formula)))
        return
    if mode == "value":
        quantity = cur
    elif mode == "pct":
        if prev == 0:
            result.add(Finding(
                "numeric_recompute", ESCALATE, "ZERO-BASELINE",
                f"coverage_guard {guard.get('label', formula)!r}: previous value "
                f"is 0, cannot compute percent change"))
            return
        quantity = (cur - prev) / prev * 100
    else:  # abs
        quantity = cur - prev

    op = _CMP.get(guard["op"])
    if op is None:
        result.add(Finding("numeric_recompute", ESCALATE, "GUARD-CONFIG",
                           f"unknown coverage_guard op {guard['op']!r}"))
        return
    triggered = op(quantity, guard["threshold"])
    label = guard.get("label", formula)
    result.audit.append(
        f"  coverage_guard[{label}]: {quantity:+.2f} {guard['op']} "
        f"{guard['threshold']} → {'TRIGGERED' if triggered else 'clear'}")
    if not triggered:
        return

    region_name = guard.get("region", "document")
    region = output_text
    if region_name == "headline":
        m = re.search(r"^##\s", output_text, re.MULTILINE)
        region = output_text[: m.start()] if m else output_text
    require_any = guard.get("require_any", [])
    if require_any and not any(tok in region for tok in require_any):
        where = " in the headline/lede" if region_name == "headline" else ""
        result.add(Finding(
            "numeric_recompute", FIXABLE, "COVERAGE-GUARD",
            f"{label}: condition met ({quantity:+.2f} {guard['op']} "
            f"{guard['threshold']}) but no required warning token "
            f"{require_any}{where} — mandated signal omitted", label))


_CMP = {
    ">=": lambda a, b: a >= b, ">": lambda a, b: a > b,
    "<=": lambda a, b: a <= b, "<": lambda a, b: a < b,
    "==": lambda a, b: a == b, "!=": lambda a, b: a != b,
}


def _direction_screen(truth, output_text, heading, result):
    """Flag prose whose direction word contradicts the recomputed WoW sign."""
    # scan prose OUTSIDE the verification table region (everything before it)
    prose = output_text[: _heading_start(output_text, heading)] if heading else output_text
    for segment in split_sentences(prose):
        for label, t in truth.items():
            if label not in segment or abs(t["wow"]) < _DIRECTION_THRESHOLD:
                continue
            low = segment.lower()
            if any(_word_present(tok, low) for tok in NEGATION_TOKENS):
                continue  # negation makes polarity ambiguous → don't false-flag
            pos = any(_word_present(w, low) for w in POSITIVE_WORDS)
            neg = any(_word_present(w, low) for w in NEGATIVE_WORDS)
            if pos and neg:
                continue  # mixed → ambiguous
            if pos and t["wow"] < 0:
                result.add(Finding(
                    "numeric_recompute", FIXABLE, "DIRECTION-CONFLICT",
                    f"{label}: prose reads as UP but recomputed WoW is "
                    f"{t['wow']:+.2f} (down) — “{segment[:60]}”", label))
            elif neg and t["wow"] > 0:
                result.add(Finding(
                    "numeric_recompute", FIXABLE, "DIRECTION-CONFLICT",
                    f"{label}: prose reads as DOWN but recomputed WoW is "
                    f"{t['wow']:+.2f} (up) — “{segment[:60]}”", label))


def _heading_start(text, heading):
    """Char offset of the heading LINE itself (to cut prose before the table)."""
    m = re.search(r"^#{1,6}\s*.*" + re.escape(heading) + r".*$",
                  text, re.IGNORECASE | re.MULTILINE)
    return m.start() if m else len(text)
