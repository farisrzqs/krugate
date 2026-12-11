# BLOCKERS — what still needs Docker / eval / accounts (8 Dec 2026)

Ordered by what unblocks the most work. Nothing below is a surprise: the
research file (§12) already listed Docker as blocker #1, and it is still
blocker #1.

## 1. Docker — BLOCKER #1 (nothing in the official validation path runs without it)

- `docker`: command not found on this VM (verified 7 Dec and again 8 Dec).
- `kit check` and `eval/run.py` both need Docker (build + smoke + MCP test
  + dev runs in containers). Without it, no official validation is possible.
- This VM: 4 CPUs (`nproc`), 7 GB RAM, 45 GB free disk. The eval guide
  wants ~6 CPU / 16 GB per task run; the VM is below that, so even with
  Docker, full 29-task runs will be slow and may need subset-first runs.
- Options (in order of preference):
  1. Install Docker on this VM (needs root/apt — not attempted in this session).
  2. Borrow a machine/CI runner with Docker and run the kit there.
  3. Cloud VM with Docker (paid — needs Yang Mulia's approval; not free).
- What was done WITHOUT Docker (this session): all harness code, all
  unit tests, all 3 figures, the full writeup draft. What CANNOT be done
  without it: `kit check`, dev-set runs, artifacts, any measured number
  in the writeup.

## 2. PLE kit + submission template — not cloned yet

- Clone `github.com/google-research/ple` and
  `github.com/physical-engineerings-last-exam/submission-template` next to
  this repo, then run `kit check` on the template UNCHANGED first to get a
  baseline (per research §13). Do this on the Docker machine, not here.
- Two field-level unknowns must be resolved from `kit/protocol.py` (NOT
  guessed): the exact task-container URL field in the evaluator's task
  message, and the exact `read_file`/`write_file` response shape
  (`content_base64` vs other). Both are marked VERIFY in `serve.py` and
  `taskbridge.py`.

## 3. Dev dataset (gated Hugging Face) — access not yet requested

- Dataset `google/physical-engineerings-last-exam` on Hugging Face is
  gated: needs an HF account + access request + read token.
- No token exists on this machine; none was requested in this session
  (needs Yang Mulia's HF account / approval to use it).

## 4. Model access for dev runs — not configured

- Local dev may use any open-weight / personal-API model; the kit's model
  proxy (`kit/model_proxy/start.sh`, LiteLLM) serves `google-cloud/*`
  models locally. Needs `uv` + Harbor 0.20.0 (`uv tool install
  harbor==0.20.0 --with websockets`) on the Docker machine.
- No model calls were made in this session (no keys, no proxy running).
- Cost warning from research: a full 29-task × 3-run validation with a
  frontier model costs ~$1,500 at paper rates (Opus 5.5: $17.18/task).
  Strategy stands: develop on cheap models (Gemma 4 26B / gpt-oss 120B),
  validate at the end on the target model only.

## 5. GitHub repo + Kaggle writeup — not created

- No repo exists yet (research noted a repo "under the name barslows701"
  was mentioned in an old log but NOT verified — do not assume it exists).
- Steps at submit time: create repo, commit code + `submission.yaml` +
  `artifacts/` in ONE commit, push, put the 40-char SHA at the top of the
  Kaggle writeup, link the repo under Project Links, click Submit
  (a draft is NOT judged).
- Deadline: **5 Jan 2027 23:59 UTC = 6 Jan 2027 06:59 WIB**. ~28 days left
  (8 Dec 2026). Research plan §13: days 1–2 setup, 3–5 baseline subset,
  6–12 KruGate + ablations, 13–20 full dev runs, 21–26 writeup + final
  `kit check`, 27–29 buffer + submit. We are effectively at day 1–2 of
  that plan with the code half-written and the setup not started.

## 6. Known code gaps (in-repo, not blockers for the next step)

- `serve.py`: verification-round repair pass not yet wired into the solver
  loop (round 2 re-checks the same artifact; Arbiter keeps best snapshot).
- Geometry/clash check (ifcopenshell) designed, not implemented.
- `digest.py` PDF path needs `pdftotext` (present on this VM,
  `/usr/bin/pdftotext`); on the build container it must be installed or
  the PDF branch degrades to "no rule lines" — decide at build time.
- `submission.yaml` `model_api` is a placeholder until the Pareto decision.

## 7. Rules reminder (standing)

- Kaggle work is SOLO Kuro lane. Oyen/Telon are excluded from Kaggle work
  by the rules — do not involve them, do not share competition code/data
  with them or anyone outside the team.
- No betting, enter+comment only where relevant; this competition is a
  writeup+repo submission, not a make.fun bounty.

## Update 9 Dec 2026 (free progress session)
- Protocol VERIFY unknowns RESOLVED (ple/docs/protocol.md): no task URL;
  same-connection requests, content_b64, done/final_message, MODEL_NAME,
  PORT 8765. serve.py + taskbridge.py rewritten; tests 27/27.
- submission.yaml fixed (license key rejected by kit; minimal-sample
  install/serve). krugate/ is now its own git repo (commit f7485a1).
- Mock model + fake evaluator: smoke/MCP equivalents PASS locally
  (work/mock_model.py, work/fake_evaluator_test.py).
- Kit check with mock proxy: submission.yaml PASS, files WARN (pre-git),
  build FAIL — container create `create keyring: Operation not permitted`.
  Docker remains blocker #1 on this VM. Detail: ../PROGRESS-20261209.md.

## Update 11 Dec 2026 (free progress session)
- Tests 33/33; fake-evaluator smoke+MCP re-run PASS (scripted mock, $0).
- Seeded-defect checker measurements: measurements/local_measurements.json
  (unit 60/60, contract 60/60, conflict 40/40, Arbiter 50/50, 0 false
  alarms; digest median 1.15 ms). Fig2/Fig3 regenerated from them; Fig2
  score curve remains published data until measurements/dev_results.json
  exists (real eval/run.py output).
- Writeup body 1,957 words; every remaining TBD mapped to the exact run
  that fills it (TBD ledger in WRITEUP-DRAFT.md header). No dev-set
  number invented.
- Still blocked: Docker container-create on this VM (kit build stage);
  HF dataset google/physical-engineerings-last-exam gated (account
  holder must request access — not bypassed); dev model undecided
  (paid proxy needs approval, or a free-tier key).
