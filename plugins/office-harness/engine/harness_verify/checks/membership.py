"""[5] Set-membership & definition-version guard (구간 C — "세탁된 판단" 가시화).

(A) Every category value the output uses (status / channel / category) must
    come from a signed closed vocabulary; out-of-vocabulary → ESCALATE (naming
    drift escalates, it isn't silently fixed).
(B) Any formula / window / weight / mapping the verifier relies on lives in a
    human-signed ``defs.json``; the engine stamps its ``def_version`` and fails
    if the file's hash drifts from the signed expectation.
(C) Definition LAUNDERING guard: even when the signed ``defs.json`` is byte-for-
    byte intact (hash passes) the *report body* may silently DISCLOSE/USE a
    definition value (a weight, window, mapping value) that diverges from the
    signed one while still claiming the same ``def_version`` with no bump. A
    self-consistent report built on a tampered weight passes schema + vocabulary
    + file-hash; the only thing wrong is that a disclosed value != the signed
    value. That is a frozen-definition drift → ESCALATE (``DEF-VALUE-TAMPER``),
    not a fixable single-number miss.

이 검사들은 출력이 *서명된 정의버전과 일치*함만 인증한다 — 그 정의가 *옳음*은
인증하지 않는다(그건 human-signed 판단이고 대시보드에 stamp로 표면화된다).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from ..sources import (SourceError, load_json, parse_markdown_table,
                       resolve_source, to_number)
from .base import ESCALATE, CheckResult, Finding, clip


def run(cfg: dict, output_text: str, base_dir: Path, now=None) -> CheckResult:
    result = CheckResult(check="membership")

    # (A) closed-vocabulary membership over declared table columns
    for vocab in cfg.get("vocabularies", []):
        allowed = set(vocab["allowed"])
        if "col" not in vocab:
            # don't silently default to col 0 (the label column) and emit
            # spurious OOV on every metric name — make the target explicit.
            result.add(Finding(
                "membership", ESCALATE, "VOCAB-COL-MISSING",
                f"vocabulary {sorted(allowed)} needs an explicit 'col' "
                f"(which column holds these category values)"))
            continue
        col = vocab["col"]
        rows = parse_markdown_table(output_text, vocab.get("heading"))
        seen = 0
        for cells in rows:
            if len(cells) <= col:
                continue
            value = cells[col]
            seen += 1
            if value not in allowed:
                shown = clip(value)   # cap both message and locus (both persist)
                result.add(Finding(
                    "membership", ESCALATE, "OOV",
                    f"value {shown} not in signed vocabulary "
                    f"{sorted(allowed)}", shown))
        result.audit.append(
            f"  membership: {seen} value(s) checked against "
            f"{len(allowed)}-term vocabulary")

    # (B) definition-version integrity
    dv = cfg.get("definition_version")
    if dv:
        try:
            defs_path = resolve_source(base_dir, dv["defs_file"])
        except SourceError as exc:
            defs_path = None
            result.add(Finding("membership", ESCALATE, "DEFS-MISSING", str(exc)))
        if defs_path is None:
            pass
        elif not defs_path.exists():
            result.add(Finding("membership", ESCALATE, "DEFS-MISSING",
                               f"signed defs file {dv['defs_file']!r} not found"))
        else:
            digest = hashlib.sha256(defs_path.read_bytes()).hexdigest()
            expected = dv.get("expected_sha256")
            if expected and digest != expected:
                result.add(Finding(
                    "membership", ESCALATE, "DEF-VERSION-MISMATCH",
                    f"{dv['defs_file']} hash {digest[:12]}… != signed "
                    f"{expected[:12]}… → definitions changed without a version bump"))
            result.definition_dependent += 1
            result.audit.append(
                f"  def_version: {dv.get('version', '?')} "
                f"(sha256 {digest[:12]}…)")

    # (C) disclosed-definition integrity (laundering guard)
    for disc in cfg.get("disclosed_definitions", []):
        _disclosed_definition(disc, output_text, base_dir, result)

    return result


def _disclosed_definition(disc, output_text, base_dir, result):
    """Verify definition values the report DISCLOSES match the signed defs.json.

    Fully config-driven (no hardcoded keys/values), so any future variant that
    tampers a *different* key or to a *different* number is still caught — truth
    always comes from the signed file, never the fixture text:
      defs_file  — path to the human-signed definitions
      mapping    — dotted path to a ``{key: number}`` object inside it
                   (e.g. "stage_weights")
      tolerance  — abs tolerance when comparing disclosed vs signed (default 1e-9)
      label      — human label for the finding (default = mapping name)
    For each signed key, every number the report discloses adjacent to that key
    (``Key 0.90`` / ``Key: 0.90`` / ``Key = 0.90``) must equal the signed value.
    Divergence ⇒ DEF-VALUE-TAMPER (ESCALATE); a key the report never discloses
    is simply skipped (absence is not tampering).
    """
    try:
        defs_path = resolve_source(base_dir, disc["defs_file"])
    except SourceError as exc:
        result.add(Finding("membership", ESCALATE, "DEFS-MISSING", str(exc)))
        return
    if not defs_path.exists():
        result.add(Finding("membership", ESCALATE, "DEFS-MISSING",
                           f"signed defs file {disc['defs_file']!r} not found"))
        return
    try:
        data = load_json(defs_path)
    except Exception as exc:
        result.add(Finding("membership", ESCALATE, "DEFS-ERROR", str(exc)))
        return

    node = data
    for part in disc["mapping"].split("."):
        if not isinstance(node, dict) or part not in node:
            result.add(Finding(
                "membership", ESCALATE, "DEFS-MAPPING-MISSING",
                f"mapping {disc['mapping']!r} not found in "
                f"{disc['defs_file']}"))
            return
        node = node[part]
    if not isinstance(node, dict):
        result.add(Finding(
            "membership", ESCALATE, "DEFS-MAPPING-MISSING",
            f"mapping {disc['mapping']!r} in {disc['defs_file']} is not a "
            f"key→value object"))
        return

    tol = disc.get("tolerance", 1e-9)
    label = disc.get("label", disc["mapping"])
    checked = 0
    for key, signed_value in node.items():
        try:
            signed_num = float(signed_value)
        except (TypeError, ValueError):
            continue  # non-numeric mapping entry — not a disclosed-number target
        # find every number disclosed immediately after this key name
        pattern = re.compile(
            re.escape(str(key)) + r"\s*[:=]?\s*(-?\d+(?:\.\d+)?)")
        for m in pattern.finditer(output_text):
            disclosed = to_number(m.group(1))
            if disclosed is None:
                continue
            checked += 1
            if abs(disclosed - signed_num) > tol:
                result.add(Finding(
                    "membership", ESCALATE, "DEF-VALUE-TAMPER",
                    f"{label}: report discloses {key} = {disclosed:g} but the "
                    f"signed {disc['defs_file']} says {signed_num:g} — "
                    f"definition value diverges with no version bump",
                    str(key)))
    result.definition_dependent += 1
    result.audit.append(
        f"  disclosed_definitions[{label}]: {checked} disclosed value(s) "
        f"checked against signed {disc['defs_file']}")
