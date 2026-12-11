"""KruGate — a crew-of-checkers agent harness for PLE.

Roles (modules, not people):
  surveyor  (digest.py)   — structured input digest at task start.
  planner   (planner.py)  — work plan + evidence list per deliverable.
  solver    (model.py)    — the target model, via the evaluator's proxy.
  checker   (units.py, contract.py, lookup.py) — deterministic, no model calls.
  arbiter   (arbiter.py, budget.py) — done-gate, <=2 verification rounds.
  bridge    (taskbridge.py) — minimal stdlib WebSocket client for the PLE protocol.
"""

__version__ = "0.1.0-draft"
