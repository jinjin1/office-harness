"""[3] Coverage gate (구간 B/C — "누락"을 막는다).

Reusable rule: *if the set of things a report must address can be expressed as
a filter over the source, that's not a rubric hope — it's a verifier check.*
The required key set is computed deterministically from a declarative filter
(no code), then each key's stable identifier must appear in the output.

Optional ``exclude_heading``: drop the region at/after a self-attested heading
(e.g. the report's own "Coverage map") before searching. Without this, a report
could satisfy coverage just by *listing* a required key in its own coverage
table while omitting it from the substantive body — the table marks itself
covered. Scoping to the body before that heading forces the key to actually be
addressed, mirroring the citation check's ``exclude_heading`` semantics.

다뤄야 할 항목 집합을 소스 필터로 선언 → 각 키가 출력 본문에 등장하는지 강제. 누락 →
FIXABLE(에이전트가 추가 가능). 필터 컬럼 부재 → ESCALATE. 자기 신고용 표(Coverage
map)는 exclude_heading 으로 제외해 표만 채워 통과하는 부정행위를 차단한다.
"""

from __future__ import annotations

import re
from pathlib import Path

from ..sources import find_heading, load_csv_rows, load_json, resolve_source
from .base import ESCALATE, FIXABLE, CheckResult, Finding

_OPS = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    ">": lambda a, b: _num(a) > _num(b),
    "<": lambda a, b: _num(a) < _num(b),
    ">=": lambda a, b: _num(a) >= _num(b),
    "<=": lambda a, b: _num(a) <= _num(b),
    "in": lambda a, b: a in b,
    "not_in": lambda a, b: a not in b,
}


def _num(x):
    return float(str(x).replace(",", "").strip())


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="coverage")
    key_field = cfg["key_field"]

    try:
        source = resolve_source(base_dir, cfg["source"])
        if cfg.get("format", "csv") == "json":
            rows = load_json(source)
        else:
            rows, _ = load_csv_rows(source)
    except Exception as exc:
        result.add(Finding("coverage", ESCALATE, "SOURCE-ERROR", str(exc)))
        return result

    filters = cfg.get("filters", [])
    required = []
    try:
        for row in rows:
            if all(_match(row, f) for f in filters):
                if key_field not in row:
                    raise KeyError(key_field)
                required.append(str(row[key_field]))
    except KeyError as exc:
        result.add(Finding(
            "coverage", ESCALATE, "FIELD-MISSING",
            f"filter/key field {exc} absent in {source.name} → can't derive "
            f"coverage set"))
        return result
    except ValueError as exc:
        result.add(Finding(
            "coverage", ESCALATE, "NON-NUMERIC",
            f"numeric filter op hit a non-numeric value in {source.name} "
            f"({exc}) → can't derive coverage set"))
        return result

    region = output_text
    if cfg.get("exclude_heading"):
        if find_heading(output_text, cfg["exclude_heading"]) is not None:
            m = re.search(
                r"^#{1,6}.*" + re.escape(cfg["exclude_heading"]) + r".*$",
                output_text, re.IGNORECASE | re.MULTILINE)
            region = output_text[: m.start()] if m else output_text

    missing = [k for k in required if k not in region]
    result.audit.append(
        f"  coverage: {len(required) - len(missing)}/{len(required)} required "
        f"keys present"
        + (f"; missing: {missing}" if missing else ""))
    for k in missing:
        result.add(Finding(
            "coverage", FIXABLE, "UNCOVERED",
            f"required item {k!r} (per filter) does not appear in output", k))
    return result


def _match(row: dict, f: dict) -> bool:
    field = f["field"]
    if field not in row:
        raise KeyError(field)
    op = _OPS.get(f["op"])
    if op is None:
        raise KeyError(f"op:{f['op']}")
    return op(row[field], f["value"])
