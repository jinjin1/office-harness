"""runs/<id>.json — the canonical, role-agnostic run record + typed verdict.

Storage is separated from presentation: the dashboard reads ONLY runs/*.json.
Color is driven by the typed verdict, never by verifier_exit — so a run that
passes the deterministic gate but stalls the judgment gate is not green.

verdict: CONVERGED(=done) | CAPPED | ESCALATE | AWAITING_HUMAN.
"""

from __future__ import annotations

import json
from pathlib import Path

CONVERGED = "CONVERGED"
CAPPED = "CAPPED"
ESCALATE = "ESCALATE"
AWAITING_HUMAN = "AWAITING_HUMAN"

_STOP_CLASS = {
    CONVERGED: "convergence",
    CAPPED: "budget-cap",
    ESCALATE: "escalation",
    AWAITING_HUMAN: "escalation",
}


def compute_verdict(*, verifier_exit, eval_gate=None, no_new_findings=True,
                    budget_exhausted=False, checkpoint_required=False,
                    checkpoint_decision=None):
    """Derive the typed verdict from the loop state (see /harness-run).

    eval_gate ∈ None|'pass'|'reject'|'inconclusive'.
    checkpoint_decision ∈ None|'approve'|'revise'|'reject'.
    """
    # 1) base verdict from the two gates
    if verifier_exit == 2:
        base, reason = ESCALATE, "verifier exit-2 (can't run / human needed)"
    elif eval_gate == "inconclusive":
        base, reason = ESCALATE, "evaluator panel inconclusive (axis variance)"
    elif verifier_exit == 0 and eval_gate == "pass" and no_new_findings:
        base, reason = CONVERGED, "both gates pass, no new findings"
    elif eval_gate == "reject":
        base, reason = ESCALATE, "evaluator below cutoff (no prose re-roll)"
    elif budget_exhausted:
        base, reason = CAPPED, "budget exhausted before convergence"
    elif verifier_exit == 1:
        base, reason = CAPPED, "verifier still fixable at loop end"
    else:
        base, reason = CAPPED, "did not converge"

    # 2) overlay the human checkpoint (deterministic, can only block — never upgrade)
    if checkpoint_required:
        if checkpoint_decision == "approve":
            pass  # human approved → keep base verdict
        elif checkpoint_decision == "reject":
            return ESCALATE, "human checkpoint: rejected", _STOP_CLASS[ESCALATE]
        else:  # None or 'revise' → pending (preserve the base cause, don't mask it)
            return (AWAITING_HUMAN, f"human checkpoint pending (base: {base} — {reason})",
                    _STOP_CLASS[AWAITING_HUMAN])

    return base, reason, _STOP_CLASS[base]


def build(*, run_id, role_type, contract_version, verify_result,
          eval_result=None, loop=None, budget=None, checkpoint=None,
          no_new_findings=True, timestamp=None, matrix_rows=None,
          definition_version=None, manifest_digest=None, output_sha256=None):
    """Assemble a run record from a verify --json result + eval/loop/budget.

    ``verify_result`` is the dict emitted by ``harness_verify --json``.
    ``eval_result`` is the dict from ``harness_control.panel.aggregate`` (or None).
    """
    loop = loop or {}
    budget = budget or {}
    checkpoint = checkpoint or {}
    eval_gate = (eval_result or {}).get("gate")
    budget_exhausted = bool(loop.get("count", 0) >= (budget.get("loops_cap") or 1e9))

    verdict, reason, stop_class = compute_verdict(
        verifier_exit=verify_result.get("exit"),
        eval_gate=eval_gate,
        no_new_findings=no_new_findings,
        budget_exhausted=budget_exhausted,
        checkpoint_required=bool(checkpoint.get("required")),
        checkpoint_decision=checkpoint.get("decision"),
    )

    eval_block = None
    if eval_result is not None:
        eval_block = {
            "axes": eval_result.get("axis_medians", {}),
            "total": eval_result.get("total"),
            "max": eval_result.get("max"),
            "cutoff": eval_result.get("cutoff"),
            "honesty_floor_met": eval_result.get("honesty_floor_met"),
            "panel_scores": eval_result.get("panel_scores", []),
            "max_axis_spread": eval_result.get("max_axis_spread"),
        }

    return {
        "run_id": run_id,
        "role_type": role_type,
        "contract_version": contract_version,
        "definition_version": definition_version,
        "manifest_digest": manifest_digest,
        "output_sha256": output_sha256,  # fingerprint of the deliverable → /harness-ship identity bind
        "sources": verify_result.get("sources", []),
        "verifier_exit": verify_result.get("exit"),
        "provenance_summary": verify_result.get("provenance", {}),
        "verifier_findings": verify_result.get("findings", []),
        "eval": eval_block,
        "verdict": verdict,
        "verdict_reason": reason,
        "stop_class": stop_class,
        "loop_count": loop.get("count"),
        "loops_cap": budget.get("loops_cap"),
        "cost": budget.get("cost"),
        "cost_cap": budget.get("cost_cap"),
        "time_s": budget.get("time_s"),
        "time_cap": budget.get("time_cap"),
        "checkpoint": checkpoint,
        "matrix_rows": matrix_rows or [],
        "timestamp": timestamp,
    }


REQUIRED_FIELDS = ("run_id", "verifier_exit", "verdict", "stop_class")


def validate(record):
    """Return a list of problems (empty = valid)."""
    problems = []
    for field in REQUIRED_FIELDS:
        if record.get(field) is None:
            problems.append(f"missing required field: {field}")
    if record.get("verdict") not in _STOP_CLASS:
        problems.append(f"unknown verdict: {record.get('verdict')!r}")
    return problems


def write(path, record):
    Path(path).write_text(json.dumps(record, ensure_ascii=False, indent=2),
                          encoding="utf-8")
