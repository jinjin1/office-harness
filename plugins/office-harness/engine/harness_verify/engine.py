"""Orchestrator + CLI for the harness verifier.

Reads a declarative ``harness.config.json``, runs the enabled checks against the
agent's output (all sources read from local snapshots → deterministic), and
returns an exit code under the v3 discipline: 0 clean / 1 fixable / 2 escalate.

Usage:
    python -m harness_verify <output.md> [--config harness.config.json]
                             [--now YYYY-MM-DD] [--json]

종료코드: 0 청정 / 1 에이전트 수정가능 / 2 escalate(못 돌림·사람 필요).
양방향 메타검증: known-good → 0, known-bad → 1/2.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import CHECKS
from .checks.base import ESCALATE, FIXABLE, OK, Finding, severity_name
from .checks.freshness import resolve as _resolve_freshness_sources

_RULE = "─" * 60
_VERDICT = {
    OK: "✅ exit 0 — clean (every recomputable claim faithful to snapshot)",
    FIXABLE: "⚠️  exit 1 — FIXABLE (agent should retry only the flagged claims)",
    ESCALATE: "⛔ exit 2 — ESCALATE (can't run / human needed; do NOT auto-retry)",
}


def run_checks(config: dict, output_text: str, base_dir: Path, now=None):
    """Run the enabled checks. Returns (results, config_findings)."""
    enabled = config.get("checks") or [k for k in CHECKS if k in config]
    results, config_findings = [], []
    for check_id in enabled:
        if check_id not in CHECKS:
            config_findings.append(Finding(
                check_id, ESCALATE, "UNKNOWN-CHECK",
                f"config enables unknown check {check_id!r}; "
                f"available: {sorted(CHECKS)}"))
            continue
        section = config.get(check_id)
        if section is None:
            config_findings.append(Finding(
                check_id, ESCALATE, "CONFIG-MISSING",
                f"check {check_id!r} enabled but no {check_id!r} config section"))
            continue
        results.append(CHECKS[check_id](section, output_text, base_dir, now))
    return results, config_findings


def _aggregate(results, config_findings) -> int:
    severities = [r.severity() for r in results] + [f.severity for f in config_findings]
    return max(severities) if severities else OK


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="harness_verify", add_help=True)
    parser.add_argument("output", help="path to the agent's output file (markdown)")
    parser.add_argument("--config", default="harness.config.json",
                        help="declarative verifier config (default: ./harness.config.json)")
    parser.add_argument("--now", default=None,
                        help="deterministic 'today' (YYYY-MM-DD) for freshness checks")
    parser.add_argument("--json", action="store_true",
                        help="emit a machine-readable result for harness-run")
    args = parser.parse_args(argv)

    config_path = Path(args.config).resolve()
    output_path = Path(args.output)
    if not config_path.exists():
        print(f"⛔ config not found: {config_path}", file=sys.stderr)
        return ESCALATE
    if not output_path.exists():
        print(f"⛔ output not found: {output_path}", file=sys.stderr)
        return ESCALATE

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"⛔ invalid JSON in config {config_path}: {exc}", file=sys.stderr)
        return ESCALATE
    output_text = output_path.read_text(encoding="utf-8")
    base_dir = config_path.parent

    results, config_findings = run_checks(config, output_text, base_dir, args.now)
    exit_code = _aggregate(results, config_findings)

    if args.json:
        print(json.dumps(_as_dict(args, config, results, config_findings, exit_code, base_dir),
                         ensure_ascii=False, indent=2))
        return exit_code

    _print_human(args, config, results, config_findings, exit_code)
    return exit_code


def _print_human(args, config, results, config_findings, exit_code):
    enabled = config.get("checks") or [k for k in CHECKS if k in config]
    print(f"harness-verify · {args.output}")
    print(f"config: {args.config}  |  checks: {', '.join(enabled)}")
    print(_RULE)

    prov = {"recomputed": 0, "copied": 0, "definition_dependent": 0}
    for r in results:
        print(f"[{r.check}]")
        for line in r.audit:
            print(line)
        prov["recomputed"] += r.recomputed
        prov["copied"] += r.copied
        prov["definition_dependent"] += r.definition_dependent
    print(_RULE)
    print(f"provenance: {prov['recomputed']} recomputed · {prov['copied']} copied "
          f"· {prov['definition_dependent']} definition-dependent")

    findings = config_findings + [f for r in results for f in r.findings]
    print("\nFINDINGS:")
    if not findings:
        print("  (none)")
    else:
        for f in sorted(findings, key=lambda x: -x.severity):
            print(f"  [{f.severity} {severity_name(f.severity)}]  "
                  f"{f.check}/{f.code}  {f.message}")
    print(f"\nVERDICT: {_VERDICT[exit_code]}")


_UNFRESH_CODES = {"STALE", "HASH-MISMATCH", "SOURCE-MISSING"}


def _sources_summary(config, results, base_dir):
    """Per-source freshness for the run record / dashboard, derived from the
    freshness sources (inline + manifest). Each source is fresh unless a
    freshness finding flagged it. Empty when no freshness is declared (the
    dashboard then honestly shows '—', not a false green)."""
    fcfg = config.get("freshness")
    if not fcfg:
        return []
    try:
        sources, _ = _resolve_freshness_sources(fcfg, base_dir)
    except Exception:
        sources = fcfg.get("sources", [])
    findings = [f for r in results for f in r.findings]
    out = []
    for src in sources:
        path = src.get("path")
        unfresh = any(f.check == "freshness" and f.code in _UNFRESH_CODES
                      and path and path in f.message for f in findings)
        out.append({"path": path, "as_of": src.get("as_of"),
                    "role": src.get("role", "data"), "fresh": not unfresh})
    return out


def _as_dict(args, config, results, config_findings, exit_code, base_dir):
    def fdict(f):
        return {"severity": severity_name(f.severity), "code": f.code,
                "message": f.message, "locus": f.locus, "check": f.check}
    prov = {"recomputed": sum(r.recomputed for r in results),
            "copied": sum(r.copied for r in results),
            "definition_dependent": sum(r.definition_dependent for r in results)}
    return {
        "output": args.output, "config": args.config, "now": args.now,
        "exit": exit_code, "severity": severity_name(exit_code),
        "provenance": prov,
        "sources": _sources_summary(config, results, base_dir),
        "checks": [{"check": r.check, "severity": severity_name(r.severity()),
                    "audit": r.audit, "findings": [fdict(f) for f in r.findings]}
                   for r in results],
        "findings": [fdict(f) for f in config_findings
                     + [f for r in results for f in r.findings]],
    }
