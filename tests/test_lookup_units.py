"""Tests for krugate.lookup (BM25) and krugate.units (ledger)."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from krugate.lookup import BM25Index
from krugate.units import UnitLedger


class TestLookup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(self.tmp.name, "code.md"), "w") as fh:
            fh.write(
                "Parapet anchorage shall be designed for the component force Fpx "
                "computed per ASCE 7 Chapter 13, using the parapet weight and "
                "the seismic response coefficient for nonstructural components.\n"
                "\n"
                "The weather on site is usually dry in summer and the crew "
                "arrives at seven in the morning for the daily toolbox talk.\n")
        self.idx = BM25Index(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_finds_parapet_clause_first(self):
        hits = self.idx.search("parapet anchorage Fpx formula")
        self.assertTrue(hits)
        self.assertIn("Parapet anchorage", hits[0][2])
        self.assertEqual(hits[0][1], "code.md")

    def test_no_hits_for_unrelated_terms(self):
        self.assertEqual(self.idx.search("quantum entanglement photon"), [])

    def test_empty_index(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(BM25Index(d).search("anything"), [])


class TestUnits(unittest.TestCase):
    def test_mm_converts_to_m(self):
        led = UnitLedger()
        self.assertTrue(led.register("span", 12000, "mm", "drawing A-101"))
        self.assertAlmostEqual(led.quantities["span"].value_si, 12.0)

    def test_consistent_reregistration_ok(self):
        led = UnitLedger()
        led.register("span", 12, "m", "drawing A-101")
        self.assertTrue(led.register("span", 12000, "mm", "calc sheet"))
        self.assertEqual(led.check_done(), [])

    def test_contradiction_blocks_done(self):
        led = UnitLedger()
        led.register("span", 12, "m", "drawing A-101")
        self.assertFalse(led.register("span", 15, "m", "calc sheet"))
        self.assertTrue(any("span" in r for r in led.check_done()))

    def test_unknown_unit_never_guessed(self):
        led = UnitLedger()
        self.assertFalse(led.register("load", 5, "furlongs", "note"))
        self.assertTrue(any("furlongs" in r for r in led.check_done()))

    def test_dimension_change_is_contradiction(self):
        led = UnitLedger()
        led.register("x", 5, "m", "a")
        self.assertFalse(led.register("x", 5, "kN", "b"))


if __name__ == "__main__":
    unittest.main()
