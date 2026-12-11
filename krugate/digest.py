"""Surveyor — structured input digest (krugate/digest.py).

Runs ONCE at task start, before the solver sees anything. The digest is the
single highest-leverage intervention in the published PLE literature: Norwin Yu
measured partial 0.559 -> 0.706 and failing gates 11 -> 5 from a digest alone
("A third of the cost, seven dead ends", Nov 2026).

What the digest contains:
  1. Small tables reproduced WHOLE (never summarised away).
  2. DXF census: every layer, block and label — the model never has to guess
     what entities exist.
  3. PDF rule-line index: lines containing 'shall', '=', inequalities or
     units, from the first 14 pages (pdftotext when available).
  4. Conflict scan: lines containing superseded / differ / RFI / erected
     position / as-built, quoted VERBATIM — the drawing is not the truth;
     the record set that governs is.
  5. Opening inference: D = door, P = penetration, L = window, EY = equipment
     (heuristic, labelled as such).

Pure stdlib. No model calls. Deterministic: same folder -> same digest.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass, field

# Words that mark a line as a governing rule rather than prose.
RULE_PATTERNS = (
    re.compile(r"\bshall\b", re.I),
    re.compile(r"[=<>≤≥≠]"),
    re.compile(r"\b\d+(?:\.\d+)?\s*(?:mm|cm|m|kN|kPa|MPa|psi|kip|ft|in|A|V|kW|MW|°C|deg)\b"),
)

# Words that mark a line as a conflict between sources of truth.
CONFLICT_PATTERNS = (
    re.compile(r"\bsuperseded\b", re.I),
    re.compile(r"\bdiffer(s|ence)?\b", re.I),
    re.compile(r"\bRFI\b"),
    re.compile(r"\berected position\b", re.I),
    re.compile(r"\bas[- ]built\b", re.I),
    re.compile(r"\bfield (?:change|verify|verified)\b", re.I),
)

OPENING_LETTERS = {"D": "door", "P": "penetration", "L": "window", "EY": "equipment"}

TEXT_EXTS = {".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".ifc"}
TABLE_EXTS = {".csv", ".tsv", ".md"}
MAX_TABLE_LINES = 400  # small tables whole; bigger ones get head + row count


@dataclass
class Digest:
    task_dir: str
    files: list = field(default_factory=list)          # relative paths, sorted
    tables: dict = field(default_factory=dict)         # relpath -> full text (small) / head
    dxf_census: dict = field(default_factory=dict)     # relpath -> {layers, blocks, labels}
    rule_lines: list = field(default_factory=list)     # (relpath, pageno, line)
    conflicts: list = field(default_factory=list)      # (relpath, line) verbatim
    openings: dict = field(default_factory=dict)       # letter -> meaning, found where
    sha256: str = ""

    def render(self) -> str:
        """The digest as the solver actually receives it (plain text)."""
        out = ["# TASK DIGEST (read this before opening any file)",
               f"# sha256 of task folder: {self.sha256}",
               f"# files: {len(self.files)}"]
        out.append("\n## Files")
        out.extend(f"- {f}" for f in self.files)
        if self.tables:
            out.append("\n## Tables (reproduced whole when small)")
            for path, text in self.tables.items():
                out.append(f"\n### {path}\n{text}")
        if self.dxf_census:
            out.append("\n## DXF census")
            for path, c in self.dxf_census.items():
                out.append(f"\n### {path}")
                out.append(f"layers ({len(c['layers'])}): {', '.join(c['layers'])}")
                out.append(f"blocks ({len(c['blocks'])}): {', '.join(c['blocks'])}")
                out.append(f"labels ({len(c['labels'])}):")
                out.extend(f"  [{layer}] {label}" for layer, label in c["labels"][:200])
        if self.rule_lines:
            out.append("\n## Rule lines (PDF index — 'shall' / '=' / units)")
            for path, page, line in self.rule_lines[:300]:
                out.append(f"- {path} p.{page}: {line.strip()}")
        if self.conflicts:
            out.append("\n## CONFLICT SCAN — read first, quoted verbatim")
            out.append("These lines say the drawing is NOT the governing record.")
            for path, line in self.conflicts:
                out.append(f"- {path}: {line.strip()!r}")
        else:
            out.append("\n## Conflict scan: no superseded/RFI/as-built lines found.")
        if self.openings:
            out.append("\n## Opening inference (heuristic — verify against the legend)")
            for letter, (meaning, where) in sorted(self.openings.items()):
                out.append(f"- {letter} = {meaning} (seen in {where})")
        return "\n".join(out)


def _sha256_folder(root: str, relpaths) -> str:
    h = hashlib.sha256()
    for rel in relpaths:
        with open(os.path.join(root, rel), "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def _pdf_text(path: str, max_pages: int = 14) -> list:
    """[(page_no, text)] via pdftotext, or [] when unavailable."""
    try:
        proc = subprocess.run(
            ["pdftotext", "-f", "1", "-l", str(max_pages), "-layout", path, "-"],
            capture_output=True, timeout=120, check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    # pdftotext -layout with stdout loses page breaks; split on form feed.
    pages = proc.stdout.decode("utf-8", "replace").split("\f")
    return [(i + 1, p) for i, p in enumerate(pages) if p.strip()]


def _dxf_census(path: str) -> dict:
    layers, blocks, labels = set(), set(), []
    try:
        with open(path, "r", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return {"layers": [], "blocks": [], "labels": []}
    # DXF group-code pairs: a LAYER entry is "0" / "LAYER" / "2" / <name>.
    # The "0" guard matters: the TABLES section itself contains a bare
    # "LAYER" as the table's own name, which is not a layer.
    lines = text.splitlines()
    for i, line in enumerate(lines):
        s = line.strip()
        if s == "LAYER" and i >= 1 and lines[i - 1].strip() == "0" \
                and i + 2 < len(lines) and lines[i + 1].strip() == "2":
            layers.add(lines[i + 2].strip())
        if s == "BLOCK" and i >= 1 and lines[i - 1].strip() == "0" \
                and i + 2 < len(lines) and lines[i + 1].strip() == "2":
            blocks.add(lines[i + 2].strip())
    for m in re.finditer(r"TEXT\s*\n\s*1\s*\n([^\n]+)", text):
        labels.append(("", m.group(1).strip()))
    for m in re.finditer(r"MTEXT\s*\n\s*1\s*\n([^\n]+)", text):
        labels.append(("", m.group(1).strip()))
    # Fallback: any line that looks like a callout label (letter+digits).
    if not labels:
        for m in re.finditer(r"\b([A-Z]{1,3}-?\d{1,4}[A-Z]?)\b", text):
            labels.append(("", m.group(1)))
    # Opening inference from labels.
    return {"layers": sorted(layers), "blocks": sorted(blocks),
            "labels": labels[:500]}


def build_digest(task_dir: str) -> Digest:
    """Walk task_dir (max 50 files per the PLE spec; tolerate more) and digest it."""
    relpaths = []
    for dirpath, _dirnames, filenames in os.walk(task_dir):
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            if os.path.getsize(full) > 50 * 1024 * 1024:
                continue  # never digest a >50MB blob into the prompt
            relpaths.append(os.path.relpath(full, task_dir))
    relpaths.sort()
    d = Digest(task_dir=task_dir, files=relpaths,
               sha256=_sha256_folder(task_dir, relpaths))

    for rel in relpaths:
        full = os.path.join(task_dir, rel)
        ext = os.path.splitext(rel)[1].lower()
        if ext in TABLE_EXTS:
            try:
                with open(full, "r", errors="replace") as fh:
                    lines = fh.readlines()
            except OSError:
                continue
            if len(lines) <= MAX_TABLE_LINES:
                d.tables[rel] = "".join(lines)
            else:
                d.tables[rel] = ("".join(lines[:MAX_TABLE_LINES])
                                 + f"\n[... {len(lines) - MAX_TABLE_LINES} more rows ...]")
            # Tables are scanned for conflicts too — a superseded note often
            # lives in a markdown table or a CSV comment line.
            for line in lines:
                if any(p.search(line) for p in CONFLICT_PATTERNS):
                    d.conflicts.append((rel, line))
        elif ext == ".dxf":
            d.dxf_census[rel] = _dxf_census(full)
            for _layer, label in d.dxf_census[rel]["labels"]:
                m = re.match(r"^([A-Z]{1,2})[- ]?\d", label)
                if m and m.group(1) in OPENING_LETTERS:
                    d.openings.setdefault(m.group(1),
                                          (OPENING_LETTERS[m.group(1)], rel))
        elif ext == ".pdf":
            for page, text in _pdf_text(full):
                for line in text.splitlines():
                    if any(p.search(line) for p in RULE_PATTERNS):
                        d.rule_lines.append((rel, page, line))
                    if any(p.search(line) for p in CONFLICT_PATTERNS):
                        d.conflicts.append((rel, line))
        elif ext in TEXT_EXTS:
            try:
                with open(full, "r", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            for line in text.splitlines():
                if any(p.search(line) for p in CONFLICT_PATTERNS):
                    d.conflicts.append((rel, line))
    return d
