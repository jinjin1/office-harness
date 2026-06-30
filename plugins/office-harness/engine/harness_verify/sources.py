"""Snapshot loading and output-parsing helpers.

The engine only ever reads from local snapshots (CSV/JSON files committed
alongside the harness) so every run is deterministic — no network, no clock,
no randomness. These helpers also parse the agent's markdown output: numbers
out of table cells and the tables themselves.

엔진은 항상 로컬 스냅샷만 읽는다 → 결정론. 여기 헬퍼는 (1) 출처 스냅샷 적재,
(2) 산출물 마크다운에서 숫자/표 파싱을 담당한다.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path


class SourceError(Exception):
    """Raised when a declared source is missing or malformed — ESCALATE."""


def resolve_source(base_dir, rel) -> Path:
    """Resolve a config-declared source path *under* ``base_dir``, refusing to escape it.

    The engine only ever reads snapshots that live inside the harness folder. A
    config / sources.json from an *untrusted* harness folder must not be able to
    read arbitrary files via an absolute path (``/etc/passwd``) or ``..`` — that
    would turn the verifier (and ship's re-verify, which re-runs these very checks
    against the shipping bytes) into a file-disclosure primitive. Raises
    SourceError on escape — a malformed source, not a crash. ``.resolve()`` also
    collapses any symlink that would lead outside the root.
    """
    base = Path(base_dir).resolve()
    target = (base / str(rel)).resolve()
    if target != base and base not in target.parents:
        raise SourceError(f"source path escapes the harness root: {str(rel)!r}")
    return target


# --------------------------------------------------------------------------- #
# Source snapshots
# --------------------------------------------------------------------------- #
def load_csv_rows(path: Path, key_column: str | None = None):
    """Load a CSV. Returns (rows_list, index_by_key).

    ``rows_list`` is the rows in file order; ``index_by_key`` maps the value of
    ``key_column`` -> row dict (or ``{}`` when ``key_column`` is None).
    """
    if not path.exists():
        raise SourceError(f"source not found: {path}")
    rows = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            rows.append(dict(raw))
    index = {}
    if key_column:
        for row in rows:
            if key_column not in row:
                raise SourceError(
                    f"key_column {key_column!r} absent in {path.name}; "
                    f"columns: {list(rows[0]) if rows else []}"
                )
            index[row[key_column]] = row
    return rows, index


def load_json(path: Path):
    if not path.exists():
        raise SourceError(f"source not found: {path}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SourceError(f"invalid JSON in {path.name}: {exc}") from exc


# --------------------------------------------------------------------------- #
# Output parsing
# --------------------------------------------------------------------------- #
_NUM_RE = re.compile(r"-?\d+(?:\.\d+)?")
_MAGNITUDE_RE = re.compile(r"(?i)-?\d[\d,]*\.?\d*\s*([kmbt])\b")
_MAGNITUDE = {"k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12}


def to_number(cell: str):
    """'$92,100' / '12.3%' / '+4.7%' / '-0.7%p' / '−4.2' / '$1.2M' -> float (or None).

    Recognizes a k/M/B/T magnitude suffix on the value (e.g. ``$1.2M`` -> 1_200_000)
    so it isn't silently truncated to 1.2.
    """
    if cell is None:
        return None
    s = cell.strip().replace("−", "-").replace("–", "-")
    mult = 1.0
    mag = _MAGNITUDE_RE.search(s)
    if mag:
        mult = _MAGNITUDE[mag.group(1).lower()]
        s = s[: mag.start(1)]  # keep only the numeric part before the suffix
    for token in ("$", ",", "%", "pp", "p", "P", "+"):
        s = s.replace(token, "")
    s = s.strip()
    match = _NUM_RE.search(s)
    return float(match.group()) * mult if match else None


def find_heading(text: str, heading: str):
    """Return the character offset just after the markdown heading line whose
    text contains ``heading`` (case-insensitive), or None if not present."""
    pattern = re.compile(
        r"^#{1,6}\s*.*"
        + re.escape(heading)
        + r".*$",
        re.IGNORECASE | re.MULTILINE,
    )
    match = pattern.search(text)
    return match.end() if match else None


def parse_markdown_table(text: str, heading: str | None = None):
    """Parse the first markdown table (optionally after ``heading``).

    Returns a list of rows, each a list of stripped cell strings. The
    separator row (``| --- | --- |``) is skipped. Returns [] if no table found.
    """
    region = text
    if heading is not None:
        start = find_heading(text, heading)
        if start is None:
            return []
        region = text[start:]

    rows = []
    started = False
    sep_seen = False
    for line in region.splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            if started:
                break  # table ended
            continue
        started = True
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        # ONLY the first separator row (| --- | --- |) ends the header: discard
        # the header rows collected before it. A later all-dashes row is real data.
        if not sep_seen and cells and all(set(c) <= set("-: ") and c for c in cells):
            rows = []
            sep_seen = True
            continue
        rows.append(cells)
    return rows


def split_sentences(text: str):
    """Coarse sentence/segment split for prose scanning.

    Splits on line breaks first (office docs are bullet-heavy) then on common
    sentence terminators, keeping segments short enough to attribute a claim.
    """
    segments = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = re.split(r"(?<=[.!?。])\s+|(?<=[다요])\s+", line)
        for part in parts:
            part = part.strip(" |")
            if not part:
                continue
            # a trailing bracketed fragment (e.g. "[src: f#L2]") belongs to the
            # claim sentence it follows — don't orphan it from its anchor.
            if part.startswith("[") and segments:
                segments[-1] = f"{segments[-1]} {part}"
            else:
                segments.append(part)
    return segments
