"""Human-in-the-loop checkpoint mechanics (deterministic — the model is not
trusted to self-approve).

The agent writes ``CHECKPOINT_REQUEST.json``; a HUMAN writes
``CHECKPOINT_SIGNOFF.json`` — the agent must never write the signoff (same
isolation rule as the source of truth). This module only *reads* the two files
and reports the effective status, so a missing or non-approve signoff is a HARD
BLOCK: the run stays ``awaiting-human`` and never renders green.

에이전트는 SIGNOFF를 못 쓴다. 필수인데 없거나 'approve'가 아니면 HARD BLOCK.
"""

from __future__ import annotations

import json
from pathlib import Path

REQUEST_FILE = "CHECKPOINT_REQUEST.json"
SIGNOFF_FILE = "CHECKPOINT_SIGNOFF.json"
VALID_DECISIONS = {"approve", "revise", "reject"}


def status(run_dir, *, required: bool, now=None, sla_days=None):
    """Return the effective checkpoint status for a run directory.

    status ∈ not-required | missing-request | awaiting-human | approved
            | revise | reject | invalid-signoff | checkpoint-timeout
    """
    run_dir = Path(run_dir)
    if not required:
        return {"status": "not-required", "decision": None, "blocking": False}

    if not (run_dir / REQUEST_FILE).exists():
        # required but the agent never filed a request → cannot proceed
        return {"status": "missing-request", "decision": None, "blocking": True}

    signoff_path = run_dir / SIGNOFF_FILE
    if not signoff_path.exists():
        result = {"status": "awaiting-human", "decision": None, "blocking": True}
        return _apply_sla(result, run_dir, now, sla_days)

    try:
        signoff = json.loads(signoff_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"status": "invalid-signoff", "decision": None, "blocking": True}

    decision = signoff.get("decision")
    if decision not in VALID_DECISIONS:
        return {"status": "invalid-signoff", "decision": decision, "blocking": True}

    return {
        "status": "approved" if decision == "approve" else decision,
        "decision": decision,
        "approver": signoff.get("approver"),
        "blocking": decision != "approve",
    }


def _apply_sla(result, run_dir, now, sla_days):
    """If a request is older than the SLA and still unsigned, mark timeout
    (still not a pass — just a distinct, surfaced state)."""
    if now is None or sla_days is None:
        return result
    try:
        import datetime as _dt
        req = json.loads((run_dir / REQUEST_FILE).read_text(encoding="utf-8"))
        ts = req.get("ts")
        if ts:
            age = (_dt.date.fromisoformat(str(now)[:10])
                   - _dt.date.fromisoformat(str(ts)[:10])).days
            if age > sla_days:
                result = dict(result, status="checkpoint-timeout", age_days=age)
    except (ValueError, OSError, json.JSONDecodeError):
        pass
    return result
