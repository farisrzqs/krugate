"""planner.py — work plan + evidence list (krugate/planner.py).

From the digest and the declared deliverables, the planner writes a short
plan the solver must follow: ordered steps, the tool for each step, and the
evidence each deliverable needs. This is the "skill/tool inventory per
step" from the standing 4-point rule — it exists so the solver cannot
wander, and so a failed run can be diagnosed step by step.

The plan is data, not prose: a list of steps with explicit `evidence`
fields. The solver's system prompt (serve.py) instructs it to record, for
every deliverable claim, the digest line it came from (the evidence ledger).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Step:
    title: str
    tool: str            # digest | lookup | exec | read_file | write_file | http
    evidence: str        # what must be recorded for this step to count
    done_when: str       # observable completion condition


@dataclass
class Plan:
    task_id: str
    deliverables: list   # [(rel_path, kind, required)]
    steps: list = field(default_factory=list)

    def render(self) -> str:
        out = [f"# WORK PLAN — {self.task_id}",
               "Follow the steps in order. Do not skip the evidence column:",
               "every claim in a deliverable must cite the digest line it came from."]
        out.append("\n## Deliverables")
        for path, kind, req in self.deliverables:
            out.append(f"- {path} ({kind}) — must contain: {', '.join(req) or 'non-empty file'}")
        out.append("\n## Steps")
        for i, s in enumerate(self.steps, 1):
            out.append(f"{i}. [{s.tool}] {s.title}")
            out.append(f"   evidence: {s.evidence}")
            out.append(f"   done when: {s.done_when}")
        return "\n".join(out)


def build_plan(task_id: str, digest_text: str, deliverables: list) -> Plan:
    """Fixed skeleton — the same for every task. Task-specific content comes
    from the digest, not from planner cleverness."""
    steps = [
        Step("Read the digest end to end; note every conflict-scan line",
             "digest", "conflict lines quoted in the work log",
             "work log lists each conflict line and which source governs"),
        Step("Resolve governing clauses with BM25 lookup before calculating",
             "lookup", "quoted clause + source file per load/code value used",
             "every code value in the plan has a quoted source paragraph"),
        Step("Register every quantity in the unit ledger before using it",
             "exec", "ledger entries (value, unit, source) for each quantity",
             "ledger has zero unverified entries"),
        Step("Write the ROUGH deliverable draft (all files, all sections)",
             "write_file", "draft files exist at the declared paths",
             "contract check: files exist and are non-empty"),
        Step("Recompute key numbers via an independent code path",
             "exec", "second-path numbers + comparison table in the work log",
             "recomputed values agree within the stated tolerance, or the "
             "disagreement is logged and the conservative value is used"),
        Step("Run the deterministic checkers (units, contract, geometry)",
             "exec", "checker report with gates passed/total",
             "all gates pass, or the failure is logged with its cause"),
        Step("Arbiter decision: done / one verification round / force-close",
             "exec", "arbiter record with best-artifact label",
             "done sent only when the arbiter says so"),
    ]
    return Plan(task_id=task_id, deliverables=deliverables, steps=steps)
