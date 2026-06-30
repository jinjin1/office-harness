"""as_of-window-skip for scheduled (cron) harness runs.

For maturing data, a source-hash skip is wrong (the same window keeps changing);
the right skip key is the data's **as_of window**. This decides whether a new
run is warranted: skip only if a CONVERGED run already covers an as_of ≥ the one
on offer. A prior non-converged attempt does NOT block a retry.

maturing 데이터에서 cron skip 키는 source-hash가 아니라 as_of-window다.

CLI:  python -m harness_control.schedule <runs_dir> --as-of YYYY-MM-DD
      exit 0 = should run · exit 1 = skip (prints the reason either way)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def latest_converged_as_of(runs):
    """Max source as_of among CONVERGED runs (ISO date strings sort correctly)."""
    best = None
    for r in runs:
        if r.get("verdict") != "CONVERGED":
            continue
        for s in r.get("sources", []):
            ao = s.get("as_of")
            if ao and (best is None or ao > best):
                best = ao
    return best


def should_run(runs, as_of):
    """(run: bool, reason) — skip if a CONVERGED run already covers ``as_of``."""
    last = latest_converged_as_of(runs)
    if last is not None and as_of is not None and as_of <= last:
        return False, f"as_of {as_of} already covered by a CONVERGED run (≤ {last})"
    return True, f"as_of {as_of} not yet converged (latest converged: {last})"


def _load(runs_dir):
    runs = []
    for p in sorted(Path(runs_dir).glob("*.json")):
        try:
            runs.append(json.loads(p.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return runs


def main(argv=None):
    ap = argparse.ArgumentParser(prog="harness_control.schedule")
    ap.add_argument("runs_dir")
    ap.add_argument("--as-of", required=True, help="the data window on offer (YYYY-MM-DD)")
    args = ap.parse_args(argv)
    run, reason = should_run(_load(args.runs_dir), args.as_of)
    print(("RUN: " if run else "SKIP: ") + reason)
    return 0 if run else 1


if __name__ == "__main__":
    sys.exit(main())
