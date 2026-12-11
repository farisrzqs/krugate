"""deliverables.py — derive the deliverable list from the task instruction.

Protocol v1 has no deliverables field, so the contract checker had nothing
to check (serve.py passed []). The instruction text is the only source:
filenames named in an output context ("create/write/save/produce/output/
deliver/submit/generate ... <file>") are deliverables; quoted filenames
that were not fetched as inputs are a weaker fallback signal. Input files
merely mentioned are NOT deliverables unless an output verb governs them
(overwrite-in-place tasks). Deterministic, no model calls.

False positives cost at most one bounded repair round; false negatives
lose the missing-file gate entirely — so output-context matches win.
"""
from __future__ import annotations

import os
import re

_EXT_KIND = {"json": "json", "csv": "csv", "xlsx": "xlsx", "dxf": "dxf",
             "ifc": "ifc"}
_EXTS = ("json|csv|xlsx|dxf|ifc|pdf|txt|md|docx|pptx|step|stp|iges|igs|"
         "dwg|png|jpg|jpeg|svg|html|xml|yaml|yml")
_FILE_RE = re.compile(
    r"(?<![^\s`'\"(\[])((?:/|\./|\.\./)?(?:[\w.-]+/)*[\w][\w.-]*\.(?:" + _EXTS + r"))(?![\w-])",
    re.IGNORECASE)
_OUTPUT_RE = re.compile(
    r"\b(create|write|save|produce|output|deliver|submit|generate|export|"
    r"place|put|name[ds]?|called|file named|report|drawing|model)\b",
    re.IGNORECASE)
_QUOTED_RE = re.compile(r"[`'\"]([^`'\"]+\.(?:" + _EXTS + r"))[`'\"]",
                        re.IGNORECASE)


def _normalize(path: str, workdir: str = "") -> str | None:
    # Strip wrapping quotes/brackets and TRAILING sentence punctuation only.
    # Leading dots must survive: "../evil.txt" has to reach the ".." check
    # below intact, not be shaved into "evil.txt".
    p = path.strip().strip("`'\"()[]").rstrip(".,;:")
    if workdir and p.startswith(workdir.rstrip("/") + "/"):
        p = p[len(workdir.rstrip("/")) + 1:]
    if ".." in p.split("/"):
        return None
    p = p[2:] if p.startswith("./") else p.lstrip("/")
    if not p or p.startswith("~"):
        return None
    return p


def derive_deliverables(instruction: str, fetched=(), workdir: str = "",
                        cap: int = 20) -> list:
    """Return [(rel_path, kind, ())] in first-mention order."""
    fetched_set = {f.lstrip("./") for f in fetched}
    strong, weak = [], []
    for line in re.split(r"[\n;]", instruction or ""):
        for m in _FILE_RE.finditer(line):
            p = _normalize(m.group(1), workdir)
            if not p:
                continue
            # output verb anywhere before the filename on the same line,
            # or the filename is the object of "named/called"
            head = line[:m.start()]
            if _OUTPUT_RE.search(head):
                strong.append(p)
    for m in _QUOTED_RE.finditer(instruction or ""):
        p = _normalize(m.group(1), workdir)
        if p and p not in fetched_set:
            weak.append(p)
    out, seen = [], set()
    for p in strong + weak:
        if p in seen:
            continue
        seen.add(p)
        ext = os.path.splitext(p)[1].lstrip(".").lower()
        out.append((p, _EXT_KIND.get(ext, "any"), ()))
        if len(out) >= cap:
            break
    return out
