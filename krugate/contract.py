"""contract.py — deliverable contract check (krugate/contract.py).

Deterministic, no model calls. Given a declared deliverable list
[(relative path, kind, required keys/sheets/layers)], verify:
  * the file exists at the declared path (not a near-miss),
  * it is non-empty,
  * for JSON: the required keys exist,
  * for CSV: the required columns exist,
  * for XLSX: the required sheets exist (read from the zip central directory
    + workbook.xml, no dependency),
  * for DXF/IFC: the required layers / entity types are present (text scan).

A missing deliverable is the "artifact hilang / path salah" failure class.
The checker never writes, never "fixes" — it reports, and the arbiter
decides whether the solver gets another round.
"""

from __future__ import annotations

import csv
import json
import os
import re
import zipfile
from dataclasses import dataclass, field


@dataclass
class ContractResult:
    path: str
    ok: bool
    problems: list = field(default_factory=list)


def _check_json(path: str, keys) -> list:
    try:
        with open(path, "r", errors="replace") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        return [f"unreadable JSON: {exc}"]
    if not isinstance(data, dict):
        return ["top level is not an object"]
    return [f"missing key: {k}" for k in keys if k not in data]


def _check_csv(path: str, columns) -> list:
    try:
        with open(path, "r", newline="", errors="replace") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
    except OSError as exc:
        return [f"unreadable CSV: {exc}"]
    if header is None:
        return ["empty CSV"]
    return [f"missing column: {c}" for c in columns if c not in header]


def _check_xlsx(path: str, sheets) -> list:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            wb = zf.read("xl/workbook.xml").decode("utf-8", "replace")
    except (KeyError, zipfile.BadZipFile, OSError) as exc:
        return [f"unreadable XLSX: {exc}"]
    found = re.findall(r'<sheet[^>]+name="([^"]+)"', wb)
    missing = [s for s in sheets if s not in found]
    problems = [f"missing sheet: {s}" for s in missing]
    if not any(n.startswith("xl/worksheets/") for n in names):
        problems.append("no worksheets found in xlsx")
    return problems


def _check_text_presence(path: str, needles) -> list:
    try:
        with open(path, "r", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        return [f"unreadable file: {exc}"]
    return [f"missing required content: {n!r}" for n in needles if n not in text]


def check_deliverable(base_dir: str, rel_path: str, kind: str,
                      required=()) -> ContractResult:
    """kind: json | csv | xlsx | dxf | ifc | any. `required` = keys/columns/
    sheets/layers (or literal strings for dxf/ifc/any)."""
    full = os.path.join(base_dir, rel_path)
    res = ContractResult(path=rel_path, ok=False)
    if not os.path.isfile(full):
        res.problems.append("file does not exist at the declared path")
        return res
    if os.path.getsize(full) == 0:
        res.problems.append("file exists but is empty")
        return res
    if kind == "json":
        res.problems = _check_json(full, required)
    elif kind == "csv":
        res.problems = _check_csv(full, required)
    elif kind == "xlsx":
        res.problems = _check_xlsx(full, required)
    elif kind in ("dxf", "ifc", "any"):
        res.problems = _check_text_presence(full, required)
    else:
        res.problems.append(f"unknown deliverable kind: {kind}")
    res.ok = not res.problems
    return res


def check_all(base_dir: str, deliverables) -> list:
    """deliverables: iterable of (rel_path, kind, required)."""
    return [check_deliverable(base_dir, p, k, r) for p, k, r in deliverables]
