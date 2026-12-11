import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from krugate.deliverables import derive_deliverables

def paths(ds): return [p for p, _k, _r in ds]

class TestDeriveDeliverables(unittest.TestCase):
    def test_smoke_instruction(self):
        ins = ("Create a file named `hello.txt` in the current working "
               "directory (`/app`) whose entire content is HELLO.")
        assert paths(derive_deliverables(ins, [], "/app")) == ["hello.txt"]

    def test_output_vs_input(self):
        ins = ("Read drawings/plan.dxf and specs.pdf. Produce report.xlsx "
               "and summary.json in output/.")
        ds = derive_deliverables(ins, ["drawings/plan.dxf", "specs.pdf"], "/app")
        assert paths(ds) == ["report.xlsx", "summary.json"], ds
        assert [k for _p, k, _r in ds] == ["xlsx", "json"]

    def test_overwrite_input_is_deliverable(self):
        ins = "Update model.ifc and save it as model.ifc."
        assert "model.ifc" in paths(derive_deliverables(ins, ["model.ifc"]))

    def test_quoted_fallback_excludes_fetched(self):
        ins = "Use `input.csv` to answer. The answer goes in `answer.csv`."
        assert paths(derive_deliverables(ins, ["input.csv"])) == ["answer.csv"]

    def test_no_files_no_deliverables(self):
        assert derive_deliverables("Explain the clash.", []) == []

    def test_path_traversal_rejected(self):
        ins = "Write ../evil.txt and /app/out/report.pdf"
        assert paths(derive_deliverables(ins, [], "/app")) == ["out/report.pdf"]

if __name__ == "__main__":
    unittest.main()
