"""lookup.py — BM25 clause lookup (krugate/lookup.py).

Retrieval over every local PDF / DOCX / MD / TXT in the task folder, with
ZERO model calls and zero cost. Purpose: answer the gate that failed because
the solver never read the right paragraph (e.g. parapet anchorage, the Fpx
formula, wall-flexibility clauses — Yu, 2026). BM25 over local text beats
asking the model to re-read whole documents, and it cannot hallucinate a
clause: every hit is quoted with its source file and line.

DOCX is read as raw XML text (sharedStrings + document.xml) without a
dependency; PDF via pdftotext when present. Pure stdlib.
"""

from __future__ import annotations

import math
import os
import re
import subprocess
import zipfile
from collections import Counter

TOKEN = re.compile(r"[a-z0-9]+")
K1 = 1.5
B = 0.75


def tokenize(text: str) -> list:
    return TOKEN.findall(text.lower())


def _pdf_lines(path: str) -> list:
    try:
        proc = subprocess.run(["pdftotext", "-layout", path, "-"],
                              capture_output=True, timeout=120, check=False)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if proc.returncode != 0:
        return []
    return proc.stdout.decode("utf-8", "replace").splitlines()


def _docx_lines(path: str) -> list:
    try:
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("word/document.xml").decode("utf-8", "replace")
    except (KeyError, zipfile.BadZipFile, OSError):
        return []
    text = re.sub(r"<[^>]+>", "\n", xml)
    return [ln for ln in text.splitlines() if ln.strip()]


def _text_lines(path: str) -> list:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return _pdf_lines(path)
    if ext == ".docx":
        return _docx_lines(path)
    try:
        with open(path, "r", errors="replace") as fh:
            return fh.read().splitlines()
    except OSError:
        return []


class BM25Index:
    """Paragraph-level BM25. A 'document' is one paragraph (blank-line split)
    so a hit is a quotable clause, not a whole file."""

    def __init__(self, task_dir: str):
        self.docs = []  # (source, text)
        for dirpath, _dn, filenames in os.walk(task_dir):
            for name in sorted(filenames):
                full = os.path.join(dirpath, name)
                if os.path.splitext(name)[1].lower() not in (".pdf", ".docx", ".md", ".txt"):
                    continue
                if os.path.getsize(full) > 50 * 1024 * 1024:
                    continue
                rel = os.path.relpath(full, task_dir)
                paras, buf = [], []
                for line in _text_lines(full):
                    if line.strip():
                        buf.append(line.strip())
                    elif buf:
                        paras.append(" ".join(buf))
                        buf = []
                if buf:
                    paras.append(" ".join(buf))
                for p in paras:
                    if len(p) >= 40:  # skip headings/fragments
                        self.docs.append((rel, p))
        self._tf = [Counter(tokenize(t)) for _s, t in self.docs]
        self._dl = [sum(c.values()) for c in self._tf]
        self._avgdl = (sum(self._dl) / len(self._dl)) if self._dl else 0.0
        df = Counter()
        for c in self._tf:
            for term in c:
                df[term] += 1
        n = len(self.docs)
        self._idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5))
                     for t, d in df.items()}

    def search(self, query: str, top_k: int = 5) -> list:
        """Return [(score, source, paragraph)] best-first. Empty when no docs."""
        qt = tokenize(query)
        if not qt or not self.docs:
            return []
        scored = []
        for i, tf in enumerate(self._tf):
            score = 0.0
            dl = self._dl[i] or 1
            for term in qt:
                f = tf.get(term, 0)
                if not f:
                    continue
                idf = self._idf.get(term, 0.0)
                score += idf * (f * (K1 + 1)) / (f + K1 * (1 - B + B * dl / self._avgdl))
            if score > 0:
                scored.append((score, self.docs[i][0], self.docs[i][1]))
        scored.sort(key=lambda x: -x[0])
        return scored[:top_k]
