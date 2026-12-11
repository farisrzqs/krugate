"""Tests for krugate.contract, krugate.budget and krugate.arbiter."""

import json
import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from krugate.arbiter import Arbiter, GateSnapshot
from krugate.budget import Budget
from krugate.contract import check_all, check_deliverable


def _make_xlsx(path, sheets):
    wb = ('<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/'
          'spreadsheetml/2006/main"><sheets>'
          + "".join(f'<sheet name="{s}" sheetId="{i + 1}"/>' for i, s in enumerate(sheets))
          + "</sheets></workbook>")
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/worksheets/sheet1.xml", "<worksheet/>")


class TestContract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        with open(os.path.join(d, "calc.json"), "w") as fh:
            json.dump({"member": "B1", "demand": 12.5}, fh)
        with open(os.path.join(d, "loads.csv"), "w") as fh:
            fh.write("member,load\nB1,12.5\n")
        _make_xlsx(os.path.join(d, "book.xlsx"), ["Summary", "Calcs"])
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def test_json_ok_and_missing_key(self):
        self.assertTrue(check_deliverable(self.d, "calc.json", "json", ["member"]).ok)
        r = check_deliverable(self.d, "calc.json", "json", ["capacity"])
        self.assertFalse(r.ok)
        self.assertIn("missing key: capacity", r.problems)

    def test_missing_file(self):
        r = check_deliverable(self.d, "nope.json", "json", [])
        self.assertFalse(r.ok)
        self.assertIn("file does not exist", r.problems[0])

    def test_csv_columns(self):
        self.assertTrue(check_deliverable(self.d, "loads.csv", "csv", ["member"]).ok)
        self.assertFalse(check_deliverable(self.d, "loads.csv", "csv", ["shear"]).ok)

    def test_xlsx_sheets(self):
        self.assertTrue(check_deliverable(self.d, "book.xlsx", "xlsx", ["Summary"]).ok)
        r = check_deliverable(self.d, "book.xlsx", "xlsx", ["Drawings"])
        self.assertFalse(r.ok)

    def test_empty_file_fails(self):
        open(os.path.join(self.d, "empty.json"), "w").close()
        self.assertFalse(check_deliverable(self.d, "empty.json", "json", []).ok)

    def test_check_all(self):
        res = check_all(self.d, [("calc.json", "json", ["member"]),
                                 ("loads.csv", "csv", ["member"])])
        self.assertTrue(all(r.ok for r in res))


class TestBudgetArbiter(unittest.TestCase):
    def test_draft_due_at_quarter(self):
        b = Budget(total_s=1200, started_at=0.0)
        import time
        b.started_at = time.monotonic() - 300
        self.assertTrue(b.draft_due())
        self.assertFalse(b.exhausted())

    def test_exhausted_budget_force_closes(self):
        import time
        b = Budget(total_s=60, started_at=time.monotonic() - 61)
        arb = Arbiter()
        arb.record(GateSnapshot(1, 1, 2, artifact_label="r1"))
        self.assertEqual(arb.decide(b), "force-close")

    def test_perfect_gates_done(self):
        arb = Arbiter()
        arb.record(GateSnapshot(1, 2, 2, artifact_label="r1"))
        self.assertEqual(arb.decide(Budget()), "done")

    def test_max_rounds_force_close(self):
        arb = Arbiter(max_verify_rounds=2)
        arb.record(GateSnapshot(1, 1, 2, artifact_label="r1"))
        arb.record(GateSnapshot(2, 1, 2, artifact_label="r2"))
        self.assertEqual(arb.decide(Budget()), "force-close")

    def test_best_snapshot_kept(self):
        arb = Arbiter()
        arb.record(GateSnapshot(1, 1, 3, artifact_label="r1"))
        arb.record(GateSnapshot(2, 2, 3, artifact_label="r2"))
        self.assertEqual(arb.best.artifact_label, "r2")
        self.assertIn("r2", arb.final_label())

    def test_verify_when_rounds_remain(self):
        arb = Arbiter()
        arb.record(GateSnapshot(1, 1, 2, artifact_label="r1"))
        self.assertEqual(arb.decide(Budget()), "verify")


if __name__ == "__main__":
    unittest.main()
