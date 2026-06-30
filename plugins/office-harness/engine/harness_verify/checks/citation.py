"""[2] Citation-span traceability (구간 B 필수).

File-level provenance lifted to the sentence (span) level. The verifier cannot
judge whether a claim is *true*, but it can prove the load-bearing tokens of a
claim physically exist at the cited location in a declared snapshot.

진실 여부는 못 가려도, 클레임의 핵심 토큰이 인용된 스팬에 실재함은 증명한다.
- 안 떠둔 파일 인용 → ESCALATE (DEAD-ANCHOR)
- 인용 토큰이 스팬에 없음 → FIXABLE (SUBSTRING-MISS)
- 숫자/고유명사 있는데 앵커 없음 → FIXABLE (UNANCHORED)
"""

from __future__ import annotations

import re
from pathlib import Path

from ..sources import SourceError, find_heading, resolve_source, split_sentences
from .base import ESCALATE, FIXABLE, CheckResult, Finding

_ANCHOR_RE_DEFAULT = r"\[src:\s*([^\]]+)\]"
# A sentence is "fact-bearing" (and so needs an anchor) when it contains a number
# or an ALL-CAPS token (an ID/acronym like Q3, KPI, SSO). Defaulting to these
# avoids flagging ordinary/sentence-initial Capitalized words; opt into stricter
# proper-noun detection by overriding `require_anchor_if` in config.
_LOADBEARING_DEFAULT = r"[0-9]|\b[A-Z]{2,}\b"
_SPAN_RE = re.compile(r"^(?P<file>[^#]+)#L(?P<start>\d+)(?:-L?(?P<end>\d+))?$")


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="citation")
    snapshots = set(cfg.get("snapshots", []))
    anchor_re = re.compile(cfg.get("anchor_pattern", _ANCHOR_RE_DEFAULT))
    loadbearing = re.compile(cfg.get("require_anchor_if", _LOADBEARING_DEFAULT))
    min_verbatim = int(cfg.get("min_verbatim", 12))

    region = output_text
    if cfg.get("exclude_heading"):
        cut = find_heading(output_text, cfg["exclude_heading"])
        if cut is not None:
            # keep prose before the excluded (verification) region
            m = re.search(r"^#{1,6}.*" + re.escape(cfg["exclude_heading"]) + r".*$",
                          output_text, re.IGNORECASE | re.MULTILINE)
            region = output_text[: m.start()] if m else output_text

    # citation judges PROSE claims, not markdown structure: drop heading lines
    # (#), table rows (|), and blockquote/notes (>) before scanning so a dated
    # title or a table id isn't mistaken for an unanchored fact sentence.
    prose = "\n".join(ln for ln in region.splitlines()
                      if not ln.lstrip().startswith(("#", "|", ">")))

    span_cache: dict = {}
    for sentence in split_sentences(prose):
        # finditer + group(1 if a group exists else 0) so a custom anchor_pattern
        # with extra capture groups can't make findall return tuples.
        anchors = [(m.group(1) if m.groups() else m.group(0))
                   for m in anchor_re.finditer(sentence)]
        claim = anchor_re.sub("", sentence).strip()
        if not anchors:
            if loadbearing.search(claim):
                result.add(Finding(
                    "citation", FIXABLE, "UNANCHORED",
                    f"fact-bearing sentence has no [src:] anchor — “{claim[:70]}”"))
            else:
                result.copied += 0  # non-factual sentence: ignore
            continue

        result.copied += 1
        for target in anchors:
            span = _resolve(target.strip(), snapshots, base_dir, span_cache, result)
            if span is None:
                continue  # ESCALATE already recorded
            if not _verbatim_hit(claim, span, min_verbatim):
                result.add(Finding(
                    "citation", FIXABLE, "SUBSTRING-MISS",
                    f"no ≥{min_verbatim}-char verbatim overlap with cited span "
                    f"{target!r} — “{claim[:60]}”"))
    result.audit.append(
        f"  citation: {result.copied} anchored claim(s) checked")
    return result


def _resolve(target, snapshots, base_dir, cache, result):
    m = _SPAN_RE.match(target)
    if not m:
        result.add(Finding("citation", ESCALATE, "BAD-ANCHOR",
                           f"unparseable anchor {target!r} (want file#Lx-Ly)"))
        return None
    fname = m.group("file")
    if fname not in snapshots:
        result.add(Finding("citation", ESCALATE, "DEAD-ANCHOR",
                           f"anchor cites {fname!r} which is not a declared snapshot"))
        return None
    if target in cache:
        return cache[target]
    try:
        path = resolve_source(base_dir, fname)
    except SourceError:
        result.add(Finding("citation", ESCALATE, "DEAD-ANCHOR",
                           f"snapshot {fname!r} escapes the harness root"))
        return None
    if not path.exists():
        result.add(Finding("citation", ESCALATE, "DEAD-ANCHOR",
                           f"snapshot file {fname!r} not found on disk"))
        return None
    lines = path.read_text(encoding="utf-8").splitlines()
    start = int(m.group("start"))
    end = int(m.group("end")) if m.group("end") else start
    span = _norm("\n".join(lines[start - 1:end]))
    cache[target] = span
    return span


def _verbatim_hit(claim, span, min_verbatim):
    c = _norm(claim)
    if not c:
        return True
    if len(c) <= min_verbatim:
        return c in span
    return any(c[i:i + min_verbatim] in span for i in range(len(c) - min_verbatim + 1))
