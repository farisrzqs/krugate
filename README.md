# KruGate — agent harness for Kaggle "Agent Harness on PLE"

**Status (11 Dec 2026): DRAFT, unvalidated on the dev set.** 33/33 unit
tests pass; protocol v1 verified; local fake-evaluator smoke+MCP pass
against a scripted mock (0 paid calls); seeded-defect checker
measurements in `measurements/` (unit ledger 60/60, contract 60/60,
conflict scan 40/40, 0 false alarms). Official `kit check` build stage
and `eval/run.py` dev runs are still blocked: Docker container-create
fails on this VM and the HF dev dataset is gated (see BLOCKERS.md).
Nothing submitted to Kaggle yet; no dev-set number exists yet.

## Idea in one paragraph

Score is decided by input and by deterministic checks, not by a cleverer
model loop. KruGate is a crew of checkers: a Surveyor digests the task
folder (whole tables, DXF census, PDF rule-line index, verbatim conflict
scan), a Planner writes an ordered plan with evidence per deliverable, one
solver model drives a JSON tool loop, deterministic checkers (unit ledger,
contract check, recompute, geometry) vote with code instead of opinions,
and an Arbiter decides `done` with at most 2 verification rounds, keeping
the best artifact by gates passed. Generic model self-check is banned by
design — published measurements put it at −0.03 to flat (Yu 2026; Sniper35
2026).

## Repo layout (this is the submission root)

```
submission.yaml      # name krugate; model_api placeholder (see below)
serve.py             # harness entry: WS server + run loop (stdlib only)
LICENSE              # Apache-2.0 (full text)
requirements.txt     # intentionally empty — stdlib only, zero deps
krugate/
  __init__.py
  digest.py          # Surveyor: structured input digest
  planner.py         # work plan + evidence list per deliverable
  model.py           # model client via evaluator proxy (urllib)
  lookup.py          # BM25 clause lookup, zero model calls
  units.py           # unit ledger (SI conversion, blocks done on conflict)
  contract.py        # deliverable contract check (JSON/CSV/XLSX/DXF/IFC)
  budget.py          # 20-min budget clamp (Yu 2026 defaults)
  arbiter.py         # done-gate, max 2 verify rounds, best artifact wins
  taskbridge.py      # minimal stdlib WebSocket client (PLE protocol)
tests/               # unittest, stdlib only — 33 tests, all passing
measurements/        # seeded-defect checker measurements (free, local)
figures/             # fig1 architecture, fig2 score-vs-cost, fig3 taxonomy
make_figures.py      # regenerates figures/*.png
WRITEUP-DRAFT.md     # Stage 1 writeup draft, 1,957 words, TBD = dev-run numbers
BLOCKERS.md          # what still needs Docker / eval / accounts
artifacts/           # EMPTY — filled by eval/run.py (never hand-edited)
```

## Design decisions (why, not just what)

- **Stdlib-only Python 3.12, zero dependencies.** No `websockets` package,
  no pip install at build time: the 30-minute `debian:bookworm` build and
  the 2 GiB `/opt/harness` cap cannot fail on a download. The WebSocket
  client/server are ~200 lines of `socket` code each, loopback-tested.
- **Budget clamp 20 min (default).** Yu (2026): 20-min clamp = ⅓ cost,
  score unchanged (0.257 → 0.259); 10 min costs score (0.227).
- **Rough draft by 25% of budget.** The "stopped early / artifact missing"
  failure is prevented structurally, not by hoping.
- **Max 2 verification rounds.** Coupled constraints oscillate; the
  Arbiter keeps the best artifact by deterministic gates, not the last one.
- **Unknown units are never guessed.** The ledger records them UNVERIFIED
  and blocks `done`.

## What is NOT done yet (honest list)

1. `model_api` in `submission.yaml` is a placeholder
   (`google-cloud/gemini-4-hydrogen`) — final choice is a Pareto decision
   after the cross-model dev runs (§4 of the writeup).
2. `serve.py` has two known gaps, marked TODO in code: the exact
   task-container URL field name in the evaluator's task message must be
   verified against `kit/protocol.py`, and the repair pass inside a
   verification round is not yet wired into the solver loop (round 2
   currently re-checks the same artifact; the Arbiter still keeps the best
   snapshot, so this is safe but not yet useful).
3. Geometry/clash check via ifcopenshell is designed, not implemented —
   `ifcopenshell` is not installed here; the contract checker covers
   file/key/sheet presence only.
4. No `artifacts/`, no dev-set scores, no cross-model table — all 35 [TBD]
   slots in the writeup are real measurements waiting on Docker + eval.
5. No GitHub repo, no Kaggle writeup submitted. Deadline: 5 Jan 2027
   23:59 UTC (6 Jan 2027 06:59 WIB). ~28 days left.

## Tests

```bash
cd krugate   # the repo root (this directory)
python3 -m unittest discover -s tests -v   # 27 tests, ~0.1s, no network
python3 make_figures.py                    # regenerates figures/*.png
```

## Sources

Research file: `~/workspace/makefun/riset-kaggle-agent-harness-20261207.md`
(7 Dec 2026). Key sources: PLE paper arXiv:2610.30537; Yu (2026)
"a third of the cost, seven dead ends"; Sniper35 (2026) "the harness cliff".
