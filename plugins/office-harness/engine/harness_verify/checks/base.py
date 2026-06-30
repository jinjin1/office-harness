"""Shared types for verifier checks + the exit-code discipline.

Exit-code discipline (v3) — three levels, ESCALATE dominates:
  0 OK        : every recomputable claim is faithful to the snapshot.
  1 FIXABLE   : a single-source value/sign/citation miss — the ONLY thing the
                loop should retry (the agent can fix it).
  2 ESCALATE  : can't-run / human needed — missing or stale source, malformed
                schema, join failure, out-of-vocabulary value, def-version
                mismatch, dead anchor. The loop must NOT burn budget here.

exit 2 = 못 돌림/사람 필요, exit 1 = 에이전트가 고칠 수 있음, exit 0 = 청정.
"""

from __future__ import annotations

from dataclasses import dataclass, field

OK = 0
FIXABLE = 1
ESCALATE = 2

_SEVERITY_NAME = {OK: "OK", FIXABLE: "FIXABLE", ESCALATE: "ESCALATE"}


def severity_name(level: int) -> str:
    return _SEVERITY_NAME.get(level, str(level))


def clip(value, limit: int = 48) -> str:
    """A length-capped repr of a source-derived value, for finding messages.

    Findings get persisted to run records and rendered on the dashboard, so an
    offending cell/match must not dump an unbounded row or body (potential PII)
    into a long-lived, possibly-shared artifact. Keep enough to identify the
    problem; cap the rest. (Run records can still hold short source fragments —
    the scaffolded .gitignore keeps the folder out of git.)
    """
    s = repr(value)
    return s if len(s) <= limit else s[:limit] + "…"


@dataclass
class Finding:
    """One thing the verifier noticed. ``severity`` drives the exit code."""

    check: str
    severity: int
    code: str            # short machine tag, e.g. "VALUE-MISS", "DEAD-ANCHOR"
    message: str
    locus: str = ""      # optional: which claim/row/anchor this is about


@dataclass
class CheckResult:
    """What a single check (one of the 6 menu items) produced for this run."""

    check: str
    findings: list = field(default_factory=list)
    audit: list = field(default_factory=list)   # human-readable audit lines
    # provenance tally: how each claim this check touched is grounded
    recomputed: int = 0
    copied: int = 0
    definition_dependent: int = 0

    def severity(self) -> int:
        return max((f.severity for f in self.findings), default=OK)

    def add(self, finding: Finding) -> None:
        self.findings.append(finding)
