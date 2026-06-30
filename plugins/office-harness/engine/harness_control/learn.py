"""Run-mining: find recurring mistakes across runs/*.json and propose
role-keyed learned rules (the promotion itself is /harness-learn's call).

Promotion is deterministic: a mistake is rule-worthy when the same failure
signature appears in K≥3 DISTINCT runs (we mine runs/*.json, NOT memory). Each
candidate carries a double-guard hint: a verifier finding already HAS a code
guard; an evaluator-axis miss is memory-only and flagged for a code-guard backfill.

승격 기준은 결정론(K≥3 재발). 메모리만 있는 룰은 reminder일 뿐 → 코드 가드 백필 대상.

CLI:  python -m harness_control.learn <runs_dir> [--k 3] [--role <type>] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def mine(runs, *, k=3, role=None):
    """Return rule candidates whose failure signature recurs in ≥k distinct runs."""
    # signature -> {run_ids:set, kind, guard, label}
    sig = defaultdict(lambda: {"runs": set(), "kind": None, "guard": None, "label": None})

    for r in runs:
        if role and r.get("role_type") != role:
            continue
        rid = r.get("run_id", "?")
        rtype = r.get("role_type", "?")

        for f in r.get("verifier_findings", []):
            locus = f.get("locus") or ""
            key = (rtype, "verifier", f.get("check"), f.get("code"), locus)
            s = sig[key]
            s["runs"].add(rid)
            s["kind"] = "verifier"
            s["guard"] = f"{f.get('check')} ({f.get('code')})"  # already a code guard
            s["label"] = (f"{f.get('check')}/{f.get('code')}"
                          + (f" on {locus}" if locus else ""))

        ev = r.get("eval") or {}
        for axis, score in (ev.get("axes") or {}).items():
            if score is not None and score < 2:
                key = (rtype, "eval", axis)
                s = sig[key]
                s["runs"].add(rid)
                s["kind"] = "eval"
                s["guard"] = "memory only — BACKFILL a code guard"
                s["label"] = f"evaluator axis '{axis}' below max"

    candidates = []
    for key, s in sig.items():
        if len(s["runs"]) >= k:
            rtype = key[0]
            candidates.append({
                "role_type": rtype,
                "kind": s["kind"],
                "signature": s["label"],
                "count": len(s["runs"]),
                "runs": sorted(s["runs"]),
                "guard": s["guard"],
                "rule_line": (f"- {s['label']} recurs — add a rule. "
                              f"(basis: runs {', '.join(sorted(s['runs']))}; "
                              f"K{len(s['runs'])}) [guard: {s['guard']} + memory]"),
            })
    candidates.sort(key=lambda c: (-c["count"], c["role_type"], c["signature"]))
    return candidates


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harness_control.learn")
    ap.add_argument("runs_dir")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--role", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    runs = []
    for p in sorted(Path(args.runs_dir).glob("*.json")):
        try:
            runs.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    candidates = mine(runs, k=args.k, role=args.role)

    if args.json:
        print(json.dumps(candidates, ensure_ascii=False, indent=2))
        return 0

    print(f"run-mining {len(runs)} run(s), K≥{args.k}"
          + (f", role={args.role}" if args.role else ""))
    if not candidates:
        print("  no recurring mistakes at this threshold.")
        return 0
    print(f"  {len(candidates)} rule candidate(s):\n")
    for c in candidates:
        print(f"  [{c['role_type']}] {c['rule_line']}")
    print("\nPromote the rule-worthy ones to CLAUDE.md. A 'memory only' guard means "
          "the verifier can't yet catch it — backfill a config check where possible.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
