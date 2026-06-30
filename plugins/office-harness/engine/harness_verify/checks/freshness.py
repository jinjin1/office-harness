"""[6] Freshness & join-integrity guard (다중·가변 소스).

Generalizes "snapshot one source" → "read the source SET manifest first, every
run, before recomputing." Guards existence + content hash, staleness (only when
a deterministic ``now`` is supplied — the engine never reads the wall clock),
and join cardinality across sources so a missing/duplicate key can't silently
break a ratio.

신선도는 결정론을 위해 외부 시계를 읽지 않는다 — ``--now`` 가 주어질 때만 검사한다.
누락/해시불일치/stale/unjoinable → ESCALATE.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
from pathlib import Path

from ..sources import SourceError, load_csv_rows, load_json, resolve_source
from .base import ESCALATE, CheckResult, Finding


def resolve(cfg: dict, base_dir: Path):
    """Merge inline sources/joins with an optional ``manifest`` file (sources.json).

    The manifest may be a list of sources, or an object {sources, joins}. Lets a
    multi-source harness keep its source SET in one signed file. Raises
    SourceError if the manifest is missing/invalid.
    """
    sources = list(cfg.get("sources", []))
    joins = list(cfg.get("joins", []))
    manifest = cfg.get("manifest")
    if manifest:
        data = load_json(resolve_source(base_dir, manifest))
        if isinstance(data, dict):
            sources += data.get("sources", [])
            joins += data.get("joins", [])
        elif isinstance(data, list):
            sources += data
    return sources, joins


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="freshness")
    now_date = _parse_date(now)
    try:
        sources, joins = resolve(cfg, base_dir)
    except SourceError as exc:
        result.add(Finding("freshness", ESCALATE, "MANIFEST-ERROR", str(exc)))
        return result

    for src in sources:
        try:
            path = resolve_source(base_dir, src["path"])
        except SourceError as exc:
            result.add(Finding("freshness", ESCALATE, "SOURCE-MISSING", str(exc)))
            continue
        if not path.exists():
            result.add(Finding("freshness", ESCALATE, "SOURCE-MISSING",
                               f"declared source {src['path']!r} not found"))
            continue
        if src.get("sha256"):
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != src["sha256"]:
                result.add(Finding(
                    "freshness", ESCALATE, "HASH-MISMATCH",
                    f"{src['path']}: sha256 {digest[:12]}… != manifest "
                    f"{src['sha256'][:12]}…"))
        max_age = src.get("freshness_max_age_days")
        as_of = _parse_date(src.get("as_of"))
        if src.get("role", "data") == "data" and max_age is not None and as_of:
            if now_date is None:
                result.audit.append(
                    f"  {src['path']}: as_of {src['as_of']} (freshness skipped "
                    f"— no deterministic --now)")
            else:
                age = (now_date - as_of).days
                if age > max_age:
                    result.add(Finding(
                        "freshness", ESCALATE, "STALE",
                        f"{src['path']}: {age}d old (> {max_age}d max) as_of "
                        f"{src['as_of']}"))
                else:
                    result.audit.append(
                        f"  {src['path']}: fresh ({age}d ≤ {max_age}d)")

    for join in joins:
        _check_join(join, base_dir, result)
    return result


_KNOWN_CARDINALITIES = {"1:1", "1:N", "N:1"}


def _check_join(join, base_dir, result):
    key = join["key"]
    card = join.get("cardinality", "1:1")
    before = len(result.findings)
    if card not in _KNOWN_CARDINALITIES:
        result.add(Finding("freshness", ESCALATE, "JOIN-CARDINALITY",
                           f"unknown join cardinality {card!r}; expected one of "
                           f"{sorted(_KNOWN_CARDINALITIES)}"))
        return
    try:
        left, _ = load_csv_rows(resolve_source(base_dir, join["left"]))
        right, _ = load_csv_rows(resolve_source(base_dir, join["right"]))
    except Exception as exc:
        result.add(Finding("freshness", ESCALATE, "JOIN-SOURCE-ERROR", str(exc)))
        return
    lkeys = [r.get(key) for r in left]
    rkeys = [r.get(key) for r in right]
    if None in lkeys or None in rkeys:
        result.add(Finding("freshness", ESCALATE, "JOIN-KEY-MISSING",
                           f"join key {key!r} absent in {join['left']} or {join['right']}"))
        return
    lset, rset = set(lkeys), set(rkeys)
    # uniqueness on the "1" side(s)
    if card in ("1:1", "1:N") and len(lkeys) != len(lset):
        result.add(Finding("freshness", ESCALATE, "JOIN-DUPLICATE",
                           f"{key}: duplicate keys in {join['left']} break the "
                           f"'1' side of a {card} join"))
    if card in ("1:1", "N:1") and len(rkeys) != len(rset):
        result.add(Finding("freshness", ESCALATE, "JOIN-DUPLICATE",
                           f"{key}: duplicate keys in {join['right']} break the "
                           f"'1' side of a {card} join"))
    # coverage: every key on the "many"/equal side must have a parent
    if card == "1:1":
        unmatched = lset.symmetric_difference(rset)
    elif card == "1:N":
        unmatched = rset - lset          # right rows with no left parent
    else:  # N:1
        unmatched = lset - rset          # left rows with no right parent
    if unmatched:
        result.add(Finding(
            "freshness", ESCALATE, "JOIN-UNMATCHED",
            f"{key}: {len(unmatched)} unmatched key(s) between "
            f"{join['left']} and {join['right']}: {sorted(unmatched)[:5]}"))
    if len(result.findings) == before:
        result.audit.append(f"  join {join['left']}⋈{join['right']} on {key} ({card}) OK")


def _parse_date(value):
    if not value:
        return None
    try:
        return _dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
