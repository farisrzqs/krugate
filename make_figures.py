#!/usr/bin/env python3
"""Generate the 3 required PLE writeup figures (matplotlib, no seaborn needed).

Fig 1 — architecture diagram (boxes + arrows, drawn with patches).
Fig 2 — score vs cost from PUBLISHED literature (Yu 2026, 7-task subset):
        10-min clamp 0.227; 20-min clamp 0.259 at 2.79M input tokens;
        uncapped 0.257 at 22.75M input tokens. If measurements/dev_results.json
        exists (real eval/run.py output: [{"tokens_m":..,"score":..,"label":..}]),
        KruGate's own curve is plotted over it. Until then the only KruGate
        numbers on the figure are measured checker overhead (local_measurements).
Fig 3 — left: failure taxonomy mapped to the checker that catches it.
        Right: SEEDED-DEFECT detection measured locally 11 Dec 2026
        (measurements/run_local_measurements.py) — checker efficacy, NOT
        dev-set failure counts, which remain TBD from real traces.

Run: python3 make_figures.py  (writes figures/*.png, 200 dpi)
"""

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
os.makedirs(FIG, exist_ok=True)

NAVY = "#1f3a5f"
TEAL = "#0e7c7b"
AMBER = "#b7791f"
GREY = "#5a6b7c"
LIGHT = "#eef3f7"


def box(ax, x, y, w, h, title, body, fc="white", ec=NAVY):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03",
                                fc=fc, ec=ec, lw=1.6))
    ax.text(x + w / 2, y + h - 0.07, title, ha="center", va="top",
            fontsize=9.5, fontweight="bold", color=NAVY)
    ax.text(x + w / 2, y + h - 0.34, body, ha="center", va="top",
            fontsize=8, color="#222222")


def cell(ax, x, y, w, h, text, fc, ec, tc, bold=False, fontsize=8.5):
    """Single centered text in a rounded box (no title/body split)."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.03",
                                fc=fc, ec=ec, lw=1.6))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=fontsize, color=tc, fontweight="bold" if bold else "normal")


def arrow(ax, x1, y1, x2, y2, label="", color=NAVY):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>",
                                 mutation_scale=14, lw=1.4, color=color))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.05, label, ha="center",
                fontsize=7.5, color=color)


# ---------------------------------------------------------------- Fig 1
fig, ax = plt.subplots(figsize=(10, 5.6))
ax.set_xlim(0, 10)
ax.set_ylim(0, 5.6)
ax.axis("off")
ax.text(5, 5.45, "Figure 1 — KruGate architecture (crew of checkers, not one agent)",
        ha="center", fontsize=11, fontweight="bold", color=NAVY)

box(ax, 0.2, 3.5, 1.9, 1.5, "1 · SURVEYOR", "digest: tables whole\nDXF census · rule lines\nconflict scan (verbatim)", fc=LIGHT)
box(ax, 2.5, 3.5, 1.9, 1.5, "2 · PLANNER", "ordered steps\ntool per step\nevidence per deliverable", fc=LIGHT)
box(ax, 4.8, 3.5, 2.2, 1.5, "3 · SOLVER (model)", "one target model via proxy\nJSON tool loop · budget-clamped\nrough draft by 25%", fc="#fff7e6", ec=AMBER)
box(ax, 7.4, 3.5, 2.4, 1.5, "4 · CHECKERS", "deterministic, NO model calls\nunit ledger · contract\nrecompute · geometry/clash", fc="#e6f4f4", ec=TEAL)
arrow(ax, 2.1, 4.25, 2.5, 4.25)
arrow(ax, 4.4, 4.25, 4.8, 4.25)
arrow(ax, 7.0, 4.25, 7.4, 4.25)
# feedback loop checker -> solver
ax.annotate("", xy=(5.9, 3.5), xytext=(8.6, 3.5),
            arrowprops=dict(arrowstyle="-|>", color=TEAL, lw=1.4,
                            connectionstyle="arc3,rad=-0.35"))
ax.text(7.25, 2.85, "fix list (max 2 rounds)", ha="center", fontsize=8, color=TEAL)
box(ax, 4.0, 1.4, 2.4, 1.2, "5 · ARBITER", "done / verify / force-close\nkeeps best artifact by gates", fc="#e6f4f4", ec=TEAL)
arrow(ax, 8.6, 3.5, 6.4, 2.6)
arrow(ax, 5.2, 1.4, 5.2, 0.95)
box(ax, 3.3, 0.05, 3.4, 0.9, "done → evaluator", "deliverables + run log", fc="white", ec=GREY)
# container boundary
ax.add_patch(FancyBboxPatch((0.05, 0.05), 9.9, 5.15,
                            boxstyle="round,pad=0.02,rounding_size=0.06",
                            fc="none", ec=GREY, lw=1.2, linestyle=(0, (5, 3))))
ax.text(9.85, 0.35, "container: 2 CPU · 4 GB · 6 h/task", ha="right",
        fontsize=8, color=GREY, style="italic")
fig.savefig(os.path.join(FIG, "fig1_architecture.png"), dpi=200, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------- Fig 2
fig, ax = plt.subplots(figsize=(7.5, 4.6))
# Yu (2026): (input tokens in millions, mean score, label)
pts = [(2.79, 0.259, "20-min clamp\n398 s · 2.79M tok"),
       (22.75, 0.257, "uncapped\n2,016 s · 22.75M tok")]
ax.plot([p[0] for p in pts], [p[1] for p in pts], "o-", color=TEAL, lw=2, ms=8,
        label="measured (Yu 2026, 7-task subset)")
for x, y, lab in pts:
    ax.annotate(lab, (x, y), textcoords="offset points", xytext=(8, 10), fontsize=9)
ax.scatter([None], [None])  # no-op, keeps autoscale honest
ax.axhline(0.227, color=AMBER, ls="--", lw=1.5)
ax.annotate("10-min clamp: 0.227 (too tight — score falls)",
            (3.0, 0.227), xytext=(4.5, 0.20), fontsize=9, color=AMBER,
            arrowprops=dict(arrowstyle="->", color=AMBER))
# KruGate's own dev curve, only when real eval/run.py results exist.
dev_path = os.path.join(HERE, "measurements", "dev_results.json")
if os.path.isfile(dev_path):
    dev = json.load(open(dev_path))
    ax.plot([p["tokens_m"] for p in dev], [p["score"] for p in dev], "s-",
            color=NAVY, lw=2, ms=8, label="KruGate dev-set (measured)")
    for p in dev:
        ax.annotate(p.get("label", ""), (p["tokens_m"], p["score"]),
                    textcoords="offset points", xytext=(8, -14), fontsize=9)
# Measured KruGate checker overhead (seeded-defect run, 11 Dec 2026):
# the checkers cost zero model calls; digest build is ~1 ms.
lm_path = os.path.join(HERE, "measurements", "local_measurements.json")
if os.path.isfile(lm_path):
    lm = json.load(open(lm_path))
    ax.text(0.98, 0.06,
            "KruGate checkers (measured locally): 0 model calls,\n"
            f"digest build median {lm['digest_overhead']['median_build_ms']} ms, "
            f"digest/raw chars {lm['digest_overhead']['median_digest_to_raw_char_ratio']}×",
            transform=ax.transAxes, ha="right", fontsize=8.5, color=NAVY,
            bbox=dict(boxstyle="round,pad=0.4", fc=LIGHT, ec=NAVY))
ax.set_xscale("log")
ax.set_xlim(1.5, 60)
ax.set_ylim(0.18, 0.30)
ax.set_xlabel("Input tokens per task (millions, log scale) — cost proxy")
ax.set_ylabel("Mean dev-set score (0–1)")
ax.set_title("Figure 2 — Score vs cost: the budget clamp plateau (published data)",
             fontsize=11, fontweight="bold", color=NAVY)
ax.grid(True, alpha=0.3)
ax.legend(loc="upper left", fontsize=9)
ax.text(0.01, -0.22,
        "Source: Norwin Yu, “A third of the cost, seven dead ends” (Nov 2026). "
        "8× more tokens buys nothing (+0.002); the clamp, not more thinking, is the lever.\n"
        "These are LITERATURE numbers on a 7-task subset — KruGate's own dev-set curve is TBD (see §5).",
        transform=ax.transAxes, fontsize=8, color=GREY)
fig.savefig(os.path.join(FIG, "fig2_score_vs_cost.png"), dpi=200, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------- Fig 3
# Left: taxonomy -> checker. Right: seeded-defect detection measured locally
# (measurements/local_measurements.json). Dev-set failure COUNTS stay TBD.
fig = plt.figure(figsize=(11, 5.6))
ax = fig.add_axes([0.02, 0.04, 0.50, 0.88])
ax.set_xlim(0, 10)
ax.set_ylim(0, 5.6)
ax.axis("off")
ax.text(5, 5.45, "Failure taxonomy → checker",
        ha="center", fontsize=11, fontweight="bold", color=NAVY)
ax.text(5, 5.12, "Dev-set counts TBD from real traces (eval/run.py).",
        ha="center", fontsize=9, color="#a33d2a", fontweight="bold")
cats = [
    ("Misread drawing callout", "Surveyor: DXF census + rule lines"),
    ("Wrong code clause", "BM25 clause lookup (quoted)"),
    ("Unit error", "Unit ledger (blocks done)"),
    ("Assumption, no evidence", "Evidence ledger (claim ↔ line)"),
    ("Coupled oscillation", "Arbiter: ≤2 rounds, keep best"),
    ("Tool / MCP failure", "Bridge retry + contract re-check"),
    ("Deliverable missing/path", "Contract check (files + keys)"),
    ("Stopped early / timeout", "Budget clamp, draft by 25%"),
]
for i, (cat, checker) in enumerate(cats):
    y = 4.35 - i * 0.55
    cell(ax, 0.1, y, 4.4, 0.45, cat, "#fdeeee", "#a33d2a", "#7a2418",
         bold=True, fontsize=8.5)
    cell(ax, 5.0, y, 4.9, 0.45, checker, "#e6f4f4", TEAL, "#0b4f4e", fontsize=8.5)
    arrow(ax, 4.5, y + 0.23, 5.0, y + 0.23, color=TEAL)

ax2 = fig.add_axes([0.68, 0.16, 0.29, 0.72])
lm = json.load(open(os.path.join(HERE, "measurements",
                                 "local_measurements.json")))
rows = [
    ("Unit ledger", lm["unit_ledger"]["detected"], lm["unit_ledger"]["defects"],
     lm["unit_ledger"]["false_alarms"], lm["unit_ledger"]["clean"]),
    ("Contract check", lm["contract"]["detected"], lm["contract"]["defects"],
     lm["contract"]["false_alarms"], lm["contract"]["clean"]),
    ("Conflict scan", lm["conflict_scan"]["detected"],
     lm["conflict_scan"]["planted"],
     lm["conflict_scan"]["false_alarm_folders"],
     lm["conflict_scan"]["clean_folders"]),
    ("Arbiter best-kept", lm["arbiter_oscillation"]["best_retained"],
     lm["arbiter_oscillation"]["scenarios"], 0, 0),
]
labels = [r[0] for r in rows][::-1]
rates = [100.0 * r[1] / r[2] for r in rows][::-1]
ax2.barh(labels, rates, color=TEAL, height=0.55)
for i, r in enumerate(rows[::-1]):
    fa = f", {r[3]}/{r[4]} false alarms" if r[4] else ""
    ax2.text(97, i, f"{r[1]}/{r[2]}{fa}", va="center", ha="right", fontsize=8.5, color="white", fontweight="bold")
ax2.set_xlim(0, 100)
ax2.set_xticks([0, 50, 100])
ax2.set_xlabel("Seeded defects caught (%)")
ax2.set_title("Checker efficacy, seeded defects\n(measured locally 11 Dec 2026, 0 model calls)",
              fontsize=10, fontweight="bold", color=NAVY)
ax2.grid(axis="x", alpha=0.3)
fig.suptitle("Figure 3 — What fails, which checker catches it, and proof the checkers bite",
             fontsize=11.5, fontweight="bold", color=NAVY, y=0.99)
fig.savefig(os.path.join(FIG, "fig3_failure_breakdown.png"), dpi=200,
            bbox_inches="tight")
plt.close(fig)

print("figures written to", FIG)
for f in sorted(os.listdir(FIG)):
    print(" -", f, os.path.getsize(os.path.join(FIG, f)), "bytes")
