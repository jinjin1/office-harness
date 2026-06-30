"""[4] Schema / format guard (전 구간; 구간 D는 사실상 유일한 게이트).

Asserts the output is structurally well-formed against a declared contract:
required headings exist, declared tables have the right column count, row
cardinality, required row labels, (optionally) per-column cell patterns, plus
document-level prose rules — `forbidden_patterns` (e.g. no em-dash / emoji /
AI-slop) and `required_patterns` (e.g. numbered paragraphs). Structural problems
ESCALATE (a value retry won't help); prose-format violations are FIXABLE (the
agent can remove the slop / add the structure and retry).

형식이 깨지면 값 재시도로 못 고친다 → ESCALATE. 단 anti-slop·넘버링 같은 산문
형식 위반은 에이전트가 고칠 수 있다 → FIXABLE. 형식-전용 산출물도 손으로 짠
linter 대신 *선언된 형식 계약*을 갖는다.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..sources import find_heading, parse_markdown_table
from .base import ESCALATE, FIXABLE, CheckResult, Finding, clip


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="schema")
    _document_patterns(cfg, output_text, result)

    for heading in cfg.get("required_headings", []):
        if find_heading(output_text, heading) is None:
            result.add(Finding(
                "schema", ESCALATE, "HEADING-MISSING",
                f"required heading {heading!r} not found"))
        else:
            result.audit.append(f"  heading OK: {heading!r}")

    for spec in cfg.get("tables", []):
        heading = spec.get("heading")
        rows = parse_markdown_table(output_text, heading)
        if not rows:
            result.add(Finding(
                "schema", ESCALATE, "TABLE-MISSING",
                f"table under heading {heading!r} missing or unparseable"))
            continue
        before = len(result.findings)

        ncols = spec.get("columns")
        if ncols is not None:
            for i, cells in enumerate(rows):
                if len(cells) != ncols:
                    result.add(Finding(
                        "schema", ESCALATE, "COLUMN-COUNT",
                        f"{heading}: row {i} has {len(cells)} cols, expected {ncols}"))

        n = len(rows)
        lo, hi = spec.get("min_rows"), spec.get("max_rows")
        if lo is not None and n < lo:
            result.add(Finding("schema", ESCALATE, "ROW-CARDINALITY",
                               f"{heading}: {n} rows, expected ≥ {lo}"))
        if hi is not None and n > hi:
            result.add(Finding("schema", ESCALATE, "ROW-CARDINALITY",
                               f"{heading}: {n} rows, expected ≤ {hi}"))

        label_col = spec.get("label_col", 0)
        labels = {c[label_col] for c in rows if len(c) > label_col}
        for required in spec.get("required_labels", []):
            if required not in labels:
                result.add(Finding(
                    "schema", ESCALATE, "LABEL-MISSING",
                    f"{heading}: required row label {required!r} absent", required))

        for col_str, pattern in spec.get("cell_patterns", {}).items():
            try:
                col = int(col_str)
                rx = re.compile(pattern)
            except (ValueError, re.error) as exc:
                result.add(Finding(
                    "schema", ESCALATE, "BAD-CELL-PATTERN",
                    f"{heading}: invalid cell_patterns entry "
                    f"{col_str!r}:{pattern!r} ({exc})"))
                continue
            for i, cells in enumerate(rows):
                if len(cells) > col and not rx.search(cells[col]):
                    result.add(Finding(
                        "schema", ESCALATE, "CELL-FORMAT",
                        f"{heading}: row {i} col {col} {cells[col]!r} "
                        f"violates /{pattern}/"))

        if len(result.findings) == before:
            result.audit.append(f"  table OK: {heading!r} ({n} rows)")

    return result


def _document_patterns(cfg, output_text, result):
    """Document-level prose-format rules (FIXABLE — the agent can fix and retry).

    forbidden_patterns: regexes that must NOT appear (em-dash, emoji, AI-slop).
    required_patterns:  regexes that must appear ≥ min_count (e.g. numbered paras).
    """
    for spec in cfg.get("forbidden_patterns", []):
        try:
            rx = re.compile(spec["pattern"], re.MULTILINE)
        except re.error as exc:
            result.add(Finding("schema", ESCALATE, "BAD-PATTERN",
                               f"invalid forbidden_patterns regex {spec['pattern']!r} ({exc})"))
            continue
        hits = rx.findall(output_text)
        if hits:
            result.add(Finding(
                "schema", FIXABLE, "FORBIDDEN",
                f"{spec.get('label', spec['pattern'])}: {len(hits)} occurrence(s) "
                f"found (e.g. {clip(hits[0])}) — remove it"))
        else:
            result.audit.append(f"  no {spec.get('label', spec['pattern'])} ✓")

    for spec in cfg.get("required_patterns", []):
        try:
            rx = re.compile(spec["pattern"], re.MULTILINE)
        except re.error as exc:
            result.add(Finding("schema", ESCALATE, "BAD-PATTERN",
                               f"invalid required_patterns regex {spec['pattern']!r} ({exc})"))
            continue
        n = len(rx.findall(output_text))
        need = int(spec.get("min_count", 1))
        if n < need:
            result.add(Finding(
                "schema", FIXABLE, "MISSING-REQUIRED",
                f"{spec.get('label', spec['pattern'])}: found {n}, need ≥ {need}"))
        else:
            result.audit.append(f"  {spec.get('label', spec['pattern'])}: {n} ✓")
