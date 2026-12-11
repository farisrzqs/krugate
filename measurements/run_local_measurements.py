#!/usr/bin/env python3
"""Local, free, deterministic measurements of KruGate's own checkers.

No model calls, no dev-set data. Two kinds of genuine numbers:
1. Seeded-defect detection: plant known defects (unit contradictions,
   unknown units, missing/empty/malformed deliverables, governing-record
   conflict lines, clause lookups, oscillating repair rounds) plus clean
   controls, and count how often the deterministic checker catches the
   defect / false-alarms on the control.
2. Overhead: digest size vs raw task-folder text, and wall time of the
   digest + checkers on a synthetic task folder.

These measure the CHECKERS, not dev-set score. Dev-set numbers still
require eval/run.py on the gated dataset with a real model.
Writes measurements/local_measurements.json. Deterministic (seed 20261211).
"""
import json, os, random, statistics, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from krugate.units import UnitLedger
from krugate.contract import check_deliverable
from krugate.digest import build_digest
from krugate.lookup import BM25Index
from krugate.arbiter import Arbiter, GateSnapshot
from krugate.budget import Budget

rng = random.Random(20261211)
out = {"date": "2026-12-11", "seed": 20261211, "model_calls": 0,
       "note": "checker measurements on seeded defects; NOT dev-set scores"}

# --- 1. unit ledger: contradictions / unknown units / clean controls
det = fp = n_def = n_clean = 0
for i in range(60):
    led = UnitLedger()
    v = rng.uniform(1, 500)
    led.register("load", v, "kN", "spec p.1")
    kind = i % 3
    if kind == 0:      # same name, different value
        ok = led.register("load", v * rng.uniform(1.05, 2.0), "kN", "drawing")
    elif kind == 1:    # unknown unit
        ok = led.register("span", v, "furlongs", "note")
    else:              # dimension change
        ok = led.register("load", v, "m", "drawing")
    n_def += 1
    det += (not ok) and bool(led.check_done())
for i in range(60):
    led = UnitLedger()
    v = rng.uniform(1, 500)
    led.register("load", v, "kN", "spec p.1")
    led.register("load", v * 1000, "N", "calc")  # consistent in SI
    n_clean += 1
    fp += bool(led.check_done())
out["unit_ledger"] = {"defects": n_def, "detected": det,
                      "clean": n_clean, "false_alarms": fp}

# --- 2. contract checker: missing / empty / missing key / missing column
det = fp = n_def = n_clean = 0
with tempfile.TemporaryDirectory() as d:
    for i in range(60):
        kind = i % 4
        if kind == 0:
            r = check_deliverable(d, f"missing{i}.json", "json", ["a"])
        elif kind == 1:
            open(os.path.join(d, "empty.json"), "w").close()
            r = check_deliverable(d, "empty.json", "json", ["a"])
        elif kind == 2:
            json.dump({"x": 1}, open(os.path.join(d, "k.json"), "w"))
            r = check_deliverable(d, "k.json", "json", ["required_key"])
        else:
            open(os.path.join(d, "c.csv"), "w").write("a,b\n1,2\n")
            r = check_deliverable(d, "c.csv", "csv", ["required_col"])
        n_def += 1
        det += not r.ok
    for i in range(60):
        if i % 2:
            json.dump({"required_key": i}, open(os.path.join(d, "ok.json"), "w"))
            r = check_deliverable(d, "ok.json", "json", ["required_key"])
        else:
            open(os.path.join(d, "ok.csv"), "w").write("required_col\n1\n")
            r = check_deliverable(d, "ok.csv", "csv", ["required_col"])
        n_clean += 1
        fp += not r.ok
out["contract"] = {"defects": n_def, "detected": det,
                   "clean": n_clean, "false_alarms": fp}

# --- 3. conflict scan + digest overhead on synthetic task folders
CONFLICTS = [
    "RFI-12: erected position differs from drawing E-101; use as-built.",
    "This sheet is superseded by revision C dated 2026-11-02.",
    "Field verify: installed tray elevation differs from the model.",
    "As-built conduit route differs from drawing; RFI accepted.",
]
CLEAN = [
    "Tray width 300 mm, fill shall not exceed 40 percent.",
    "Panel schedule: load 42 kN, breaker 100 A.",
    "Cable ladder spacing = 1500 mm maximum.",
    "Ambient temperature 40 deg C for derating.",
]
det = fp = 0
ratios, times_ms = [], []
for i in range(40):
    with tempfile.TemporaryDirectory() as d:
        lines = [rng.choice(CLEAN) for _ in range(120)]
        planted = CONFLICTS[i % len(CONFLICTS)]
        lines.insert(rng.randrange(len(lines)), planted)
        open(os.path.join(d, "notes.md"), "w").write("\n".join(lines))
        open(os.path.join(d, "loads.csv"), "w").write(
            "panel,load_kN\n" + "\n".join(f"P{j},{j*3.7:.1f}" for j in range(80)))
        t0 = time.perf_counter()
        dig = build_digest(d)
        times_ms.append((time.perf_counter() - t0) * 1000)
        det += any(planted[:30] in c for _, c in dig.conflicts)
        raw = sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d))
        ratios.append(len(dig.render()) / raw)
for i in range(40):
    with tempfile.TemporaryDirectory() as d:
        lines = [rng.choice(CLEAN) for _ in range(120)]
        open(os.path.join(d, "notes.md"), "w").write("\n".join(lines))
        fp += bool(build_digest(d).conflicts)
out["conflict_scan"] = {"planted": 40, "detected": det,
                        "clean_folders": 40, "false_alarm_folders": fp}
out["digest_overhead"] = {
    "median_digest_to_raw_char_ratio": round(statistics.median(ratios), 3),
    "median_build_ms": round(statistics.median(times_ms), 2),
    "folders": len(ratios)}

# --- 4. BM25 clause lookup: planted governing clause ranked first?
hits = 0
with tempfile.TemporaryDirectory() as d:
    docs = [f"Clause {j}: general requirement number {j} for installation "
            f"workmanship and inspection records." for j in range(60)]
    docs.append("Clause 7.3: cable tray fill shall not exceed 40 percent "
                "of cross-sectional area for power cables.")
    open(os.path.join(d, "spec.md"), "w").write("\n".join(docs))
    idx = BM25Index(d)
    for q in ["cable tray fill percent", "tray fill cross-sectional area",
              "power cables fill limit"]:
        top = idx.search(q, top_k=3)
        hits += bool(top) and "7.3" in str(top[0])
out["bm25_lookup"] = {"queries": 3, "top1_governing_clause": hits}

# --- 5. arbiter under oscillation: best artifact retained, rounds capped
kept = capped = 0
for i in range(50):
    arb = Arbiter()
    scores = [rng.randrange(0, 11) for _ in range(6)]  # oscillating gates
    for r, s in enumerate(scores, 1):
        arb.record(GateSnapshot(r, s, 10, [], f"round-{r}"))
        if arb.decide(Budget()) in ("force-close", "done"):
            break
    capped += arb.rounds_done <= arb.max_verify_rounds
    kept += arb.best.gates_passed == max(scores[:arb.rounds_done])
out["arbiter_oscillation"] = {"scenarios": 50, "best_retained": kept,
                              "round_cap_respected": capped}

path = os.path.join(HERE, "local_measurements.json")
json.dump(out, open(path, "w"), indent=2)
print(json.dumps(out, indent=2))
print("written", path)
