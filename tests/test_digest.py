"""Tests for krugate.digest — run: python3 -m unittest discover -s tests -v"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from krugate.digest import build_digest

DXF_SAMPLE = """  0
SECTION
  2
TABLES
  0
TABLE
  2
LAYER
  0
LAYER
  2
A-WALL
  0
LAYER
  2
S-BEAM
  0
ENDTAB
  0
ENDSEC
  0
SECTION
  2
ENTITIES
  0
TEXT
  1
D-101
  0
TEXT
  1
P-205
  0
ENDSEC
  0
EOF
"""


class TestDigest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        with open(os.path.join(d, "loads.csv"), "w") as fh:
            fh.write("member,load_kN\nB1,12.5\nB2,9.0\n")
        with open(os.path.join(d, "plan.dxf"), "w") as fh:
            fh.write(DXF_SAMPLE)
        with open(os.path.join(d, "notes.md"), "w") as fh:
            fh.write("The beam at grid C was superseded by RFI-014; "
                     "erected position differs from the drawing.\n")
            fh.write("All members shall be checked for Fpx per ASCE 7.\n")
        self.d = d

    def tearDown(self):
        self.tmp.cleanup()

    def test_tables_reproduced_whole(self):
        dg = build_digest(self.d)
        self.assertIn("B1,12.5", dg.tables["loads.csv"])

    def test_conflict_scan_verbatim(self):
        dg = build_digest(self.d)
        self.assertTrue(any("superseded by RFI-014" in line for _p, line in dg.conflicts))
        self.assertTrue(any("erected position differs" in line for _p, line in dg.conflicts))

    def test_dxf_census_layers(self):
        dg = build_digest(self.d)
        census = dg.dxf_census["plan.dxf"]
        self.assertIn("A-WALL", census["layers"])
        self.assertIn("S-BEAM", census["layers"])

    def test_opening_inference(self):
        dg = build_digest(self.d)
        self.assertEqual(dg.openings["D"][0], "door")
        self.assertEqual(dg.openings["P"][0], "penetration")

    def test_render_contains_conflict_section(self):
        dg = build_digest(self.d)
        text = dg.render()
        self.assertIn("CONFLICT SCAN", text)
        self.assertIn("loads.csv", text)

    def test_digest_is_deterministic(self):
        a = build_digest(self.d).sha256
        b = build_digest(self.d).sha256
        self.assertEqual(a, b)


if __name__ == "__main__":
    unittest.main()
