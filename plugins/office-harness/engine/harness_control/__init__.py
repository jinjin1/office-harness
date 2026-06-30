"""office-harness control plane — deterministic helpers for the loop, evaluator
panel, human checkpoints, run records, dashboard, and run-mining.

The model orchestrates; these modules make the gate decisions reproducible:
panel aggregation, checkpoint status, typed verdict, dashboard rendering, and
K≥3 run-mining all run the same way every time, from runs/*.json.
"""

__version__ = "0.1.0"
