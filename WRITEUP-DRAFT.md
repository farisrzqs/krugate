# KruGate: a crew of checkers, not one clever agent — DRAFT WRITEUP (Stage 1)

> **STATUS: DRAFT — DO NOT SUBMIT.** Commit SHA: `[TBD — fill `git rev-parse HEAD` at submit time]`.
> Repo: `[TBD — GitHub link]`. Target model: `google-cloud/gemini-4-hydrogen` (placeholder — see §4).
> Word count (body below the line): **1,957 words** (measured 11 Dec 2026 by
> whitespace split; Kaggle's editor may count slightly differently —
> re-count in the editor before submit, limit 2,000).
> Every `[TBD: …]` slot is a number that does not exist yet: it comes from a real
> `eval/run.py` dev-set run. Nothing in this draft invents a measurement.
> Evidence update 9 Dec 2026 (not body text): protocol v1 verified against
> ple/docs/protocol.md + kit/protocol.py and serve.py rewritten to it
> (same-connection requests, content_b64, done/final_message, MODEL_NAME,
> PORT 8765); unit tests 27/27 pass; local fake-evaluator test passes kit
> smoke + MCP-shaped tasks against a scripted mock model (no inference);
> `kit check` with mock proxy: submission.yaml PASS, files WARN (no git
> repo yet), build FAIL (Docker container create blocked on this VM —
> keyring/setns EPERM, see ../PROGRESS-20261209.md). No dev-set number
> exists yet, so every TBD below stays TBD.
> Evidence update 11 Dec 2026: unit tests 33/33 pass; fake-evaluator
> smoke+MCP re-run PASS (hello.txt, mcp.txt via scripted mock, 0 paid
> calls); seeded-defect checker measurements added
> (measurements/run_local_measurements.py → local_measurements.json):
> unit ledger 60/60 defects caught, 0/60 false alarms; contract check
> 60/60, 0/60; conflict scan 40/40 planted lines, 0/40 clean folders;
> Arbiter kept best artifact 50/50 oscillating scenarios; digest build
> median 1.15 ms, digest/raw chars 1.07× (40 synthetic folders). These
> measure the checkers, not dev-set score. Fig2/Fig3 regenerated from
> them; Fig2's score curve is still published data until
> measurements/dev_results.json exists.
>
> TBD ledger — exactly what fills each remaining slot:
> - §0/§3 digest + self-check ablations, dev mean/cost: matched
>   `eval/run.py` dev runs (29 tasks × 3, digest on/off, self-check
>   on/off, same model+budget). Needs: HF dataset access
>   (google/physical-engineerings-last-exam, gated — account holder
>   requests it), working Docker, a dev model (paid proxy or free key).
> - §2 trace: one Electrical/Mechanical dev task from those runs, quoted
>   from run logs.
> - §3 Fig3 dev counts: failure taxonomy counted over the 29 traces.
> - §4 table: same 29×3 runs on two model families.
> - §5 budget points: dev runs at 10/20/25 min + uncapped, tokens logged.
> - §6 judge/dev model names: decided when those runs happen.
> - Header SHA/repo: final commit pushed to GitHub at submit time.

---

## 0. Headline finding

On the 29 public dev tasks, the score is decided before the model starts
reasoning — by what it was shown, and by what was checked without asking
it. [TBD: our digest ablation moved the dev mean from A to B at cost C;
our generic self-check ablation moved it from D to E.]
The model is not the cheapest bottleneck to fix: published baselines put
the best configuration (Claude Opus 5.5 in Claude Code) at 50.6% mean for
$17.18 per task, while harness-to-harness differences on the same model are
0.7–12.1 points against ~50 points between models (PLE paper,
arXiv:2610.30537). KruGate therefore spends its complexity on input and on
deterministic checks, and keeps the model loop deliberately boring. Our
dev-set mean is [TBD: X% over 3 runs, range Y–Z], at [TBD: $W/task],
with target model `google-cloud/gemini-4-hydrogen` (placeholder — see §4).

## 1. Architecture: a crew, not one agent

Figure 1 shows the harness. It has five roles, each a code module, not a
persona. The Surveyor runs once, before the solver sees anything, and builds
a structured digest of the task folder: small tables reproduced whole, a
census of every DXF layer, block and label, an index of PDF rule lines (lines
containing "shall", "=", or a unit), and a conflict scan — lines containing
"superseded", "differ", "RFI", or "erected position", quoted verbatim. The
drawing is not the truth; the record set that governs is, and the digest
says so up front. The Planner turns the digest and the declared deliverables
into an ordered plan: one tool per step, one piece of evidence per
deliverable, so a failed run can be diagnosed step by step instead of
argued about.

The Solver is one target model via the evaluator's proxy, driving a plain
JSON tool loop (`exec`, `read_file`, `write_file`, `http` to the task-local
MCP servers, plus BM25 lookup and unit registration). It writes a rough
draft of every deliverable by 25% of its time budget: a deliverable that
only exists at the end is one that does not exist when the budget runs out.

The Checkers are the point of the design, and they make no model calls at
all. The unit ledger registers every quantity with value, unit, source line,
and downstream use, converts to SI, and blocks `done` on a contradiction or
an unknown unit — unknown units are never guessed. The contract checker
verifies each deliverable exists at its declared path, is non-empty, and
contains its required keys, columns, or sheets. Recomputation re-derives key
numbers through an independent code path. A geometry check flags overlaps
over 1 mm where the task is spatial. Every claim in a deliverable must cite
the digest line it came from; a claim whose source file changed after
verification expires.

The Arbiter decides `done`. It never asks the model whether its work is
good. It keeps the best artifact by count of deterministic gates passed, and
it allows at most two verification rounds: on coupled constraints, repeated
repair oscillates instead of converging, and we would rather ship the best
checked artifact than the last one.

![Figure 1 — KruGate architecture](figures/fig1_architecture.svg)
*Figure 1. Surveyor → Planner → Solver ⇄ Checkers → Arbiter → done. The
dashed box is the Stage 2 container (2 CPU, 4 GB RAM, 6 h per task). The
model is reached only via the proxy; the checkers make no model calls.*

## 2. One task, two workflows: agent vs licensed engineer

[DRAFT — fill from a real dev-task trace after the first eval run. The
agent column must be quoted from run logs, not reconstructed from memory.
Priority: an Electrical or Mechanical dev task, since 41 of the 56 hidden
tasks are Electrical or Mechanical.]

A licensed engineer solving a dev task works in this order: read the
drawings and the governing record set first; identify the loads and the
clauses that govern them; compute; check against the code tables; then
write the deliverable package. The failure modes live in the first two
steps, not the arithmetic. KruGate's trajectory mirrors that order:
digest, then lookup, then ledger, then draft, then check.

[TBD: task ID and discipline. TBD: what the agent read first, which tool
calls it made, where it diverged from the engineer order.] One divergence
the literature already documents, and our digest is built to catch: in
Norwin Yu's measured runs, the largest single score gain came from the
conflict scan — an erection log stating the as-built position differed from
the drawing and was accepted by RFI. The model, given only the drawing, had
computed correctly from the wrong truth. [TBD: our own instance of this —
quote the conflicting line verbatim, show the digest entry, and the score
effect with the digest on vs off.]

Where the agent's reasoning held up: [TBD — one concrete step, with the
tool trace]. Where it took a shortcut: [TBD — e.g. a typical value assumed
without reading the log, or an old drawing used after an RFI changed it].
The domain skill that separated passes from failures in our runs was
[TBD: reading callouts / checking code tables / running a solver — name
one, with the trace that proves it].

## 3. Insight and failure analysis

**Finding 1 — score is decided by input, not by cleverness.** The model
usually calculates correctly from the numbers it was given; it fails
because it was given the wrong numbers. Our ablation: [TBD: "We added the
structured digest, and the dev score went from A to B" — matched runs,
same model, same budget, N tasks]. In the published literature the same
intervention moved partial credit 0.559 → 0.706 and failing hard gates
11 → 5 on a structural subset (Yu 2026). Mechanism: whole tables, every
DXF label counted, conflicts quoted, not paraphrased.

**Finding 2 — asking the model to check its own work fails, measurably.**
We tried the obvious thing and measured it, because the rubric asks for
failed ideas and this one is expensive to learn second-hand. Generic
self-check before finishing: [TBD: dev score A → B, cost ×C]. Numeric
cross-check by a second model pass: [TBD]. Fresh-context critic: [TBD].
Published measurements agree: generic self-check −0.03, numeric cross-check
flat at 3× cost, fresh critic inside noise (Yu 2026); an independent
week-long hill-climb found a hardened harness scoring −0.007 against its own
base (Sniper35 2026). A model cannot fix an error it does not understand;
asking it to re-read its work replays the same faulty reasoning and doubles
the bill. That is why KruGate's verification is code, not a second opinion.

**Finding 3 — coupled constraints oscillate.** On a routing task with
clash-freedom, connectivity, and coverage scored at once, fixing one metric
breaks another: [TBD: our trace — clash count and coverage across rounds].
Yu reports the same shape on the 27×21 m data-hall routing task (fix clash
→ coverage 0.55; fix coverage → 7 clashes). Our response is the Arbiter's
two-round cap and best-artifact retention, not a smarter repair prompt.

**Finding 4 — the budget is "no time to repeat", not "time to think
harder".** See §5. The failure this prevents is the quiet one: a run that
spends its budget re-reading files and re-deriving numbers, then stops
early with no deliverable at all.

Before any dev run, we verified the checkers bite on seeded defects
(11 Dec 2026, zero model calls): unit ledger caught 60/60 planted
contradictions and unknown units, contract check 60/60 missing, empty,
or malformed deliverables, conflict scan 40/40 planted governing-record
lines — each with 0 false alarms on clean controls; the Arbiter kept
the best artifact in 50/50 oscillating scenarios. Seeded defects prove
the gates fire, not that dev tasks pass.

Figure 3 maps each failure category to its checker, with those seeded
results. [TBD: dev-set counts per category across the 29 tasks, from
real traces.]

![Figure 3 — Failure taxonomy and checker efficacy](figures/fig3_failure_breakdown.svg)
*Figure 3. Left: taxonomy fixed so dev counts stay comparable across
ablations (counts TBD from traces). Right: seeded-defect detection,
measured locally.*

## 4. Cross-model generalizability

We ran the same harness on the 29 dev tasks with two models from different
families: [TBD: model 1] and [TBD: model 2]. Target for Stage 2 is a single
committed `google-cloud/<id>` in `submission.yaml` (currently
`google-cloud/gemini-4-hydrogen`, placeholder until the Pareto decision).

| Model | Dev mean (3 runs) | Range | Tokens/task | Cost/task |
|---|---|---|---|---|
| [TBD: model 1] | [TBD] | [TBD] | [TBD] | [TBD] |
| [TBD: model 2] | [TBD] | [TBD] | [TBD] | [TBD] |

What helped every model: [TBD — expected: the digest and the budget clamp,
which are input-side and model-independent]. What helped only one model:
[TBD]. How model choice shifts the trade-off: [TBD — accuracy vs token
cost in our numbers]. For reference, the published frontier point is Claude
Opus 5.5 at 50.6% mean for $17.18/task (PLE paper); the cheapest sponsored
models (Gemma 4 26B, gpt-oss 120B) are 20–40× cheaper per token, so a
mid-score cheap system can sit on the Pareto frontier even though it never
wins on raw score. Our final `model_api` is chosen by that frontier
position, not by the highest score alone. Dev artifacts may be produced
with local open-weight or personal-API models; that is disclosed here.

## 5. Efficiency and scaling

Figure 2 plots dev-set score against compute budget. The published shape
is the whole argument: a 20-minute clamp holds the score (0.259 vs 0.257
uncapped) at one third of the cost (398 s and 2.79M input tokens vs 2,016 s
and 22.75M), while a 10-minute clamp is too tight (0.227). Eight times more
tokens buys 0.002 points. The plateau is not at the top of the budget; it
is at the point where the agent stops repeating itself.

![Figure 2 — Score vs cost](figures/fig2_score_vs_cost.svg)
*Figure 2. Score vs input tokens from published measurements (Yu 2026,
7-task subset). Our own KruGate curve is [TBD — measured points at 10 /
20 / 25 minutes and uncapped, same model, matched runs].*

Our numbers: [TBD: dev mean at each budget point, with token counts,
cache-hit rate, runtime, and failed/incomplete runs included — failed runs
are counted, not silently dropped]. Estimated remaining headroom:
[TBD: what a 2× budget would buy, from the measured slope — expected:
near-flat]. Total cost of the whole dev phase: [TBD: $X across all runs,
all models].

## 6. Limitations and reproducibility

The dev set is 29 tasks; the hidden set is 56, weighted 73% Electrical
and Mechanical, so a harness tuned only to the tasks we can see will
overfit. Single-run scores vary widely — the paper reports a mean
within-cell range of 15.4 points across three repeats, with 105 of 595
cells ranging ≥30 points — so every number here is a mean of three runs
with its range, and a one-run claim is not a claim. Our local judge is
[TBD: name it]; it is not the official grader. Dev artifacts were produced
with [TBD: dev model]; the Stage 2 model is the committed `google-cloud/<id>` above.

Reproduce: clone the repo at the SHA above, run `uv run python -m kit
check` and `uv run python eval/run.py` from the PLE kit; the harness is
stdlib-only Python (install only creates the venv the samples use), so
the build has no third-party dependency step to fail. License:
Apache-2.0. PLE is a benchmark, not a professional engineering sign-off:
no deliverable here should be built from without review by a licensed
engineer. We make no ranking claim; Stage 1 is a qualification gate, and
the hidden set decides.

## References

- PLE paper, arXiv:2610.30537; competition kit, github.com/google-research/ple.
- Norwin Yu, "A third of the cost, seven dead ends", Nov 2026,
  norwinyu.github.io/en/blog/agent-harness-measured.html.
- Sniper35, "The Harness Cliff", Nov–Dec 2026,
  sniper35.github.io/blog/2026/the-harness-cliff/.
- Kaggle competition overview and rules,
  kaggle.com/competitions/physical-engineerings-last-exam.
