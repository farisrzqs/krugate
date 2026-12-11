#!/usr/bin/env python3
"""serve.py — KruGate harness entry point (PLE submission root).

Contract with the evaluator (protocol v1, verified 9 Dec 2026 against
ple/docs/protocol.md + ple/kit/protocol.py):
  * `serve` binds 0.0.0.0:$PORT (kit sets PORT=8765) within 120 seconds.
  * The evaluator connects, sends ONE task frame {type, protocol, session,
    instruction, workdir, limits, mcp_servers}, then executes the requests
    this harness sends BACK over the same connection (exec / read_file /
    write_file / http, each with a string `id`, answered by {type: result}).
    There is no task-container URL and no deliverables field.
  * Finish with one-way {"type": "done", "final_message": ...}; on
    {"type": "cancel"} send done immediately with the best summary.
  * Model name/URL/key come from MODEL_NAME / MODEL_BASE_URL / MODEL_API_KEY
    (kit models.environment); usage is reported with {"type": "usage"}.

Run loop: accept -> read task frame -> fetch workdir files via bridge ->
digest -> plan -> solver text-JSON tool loop (budget-clamped) -> checkers
-> Arbiter -> done(final_message). Stdlib only.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from krugate.arbiter import Arbiter, GateSnapshot  # noqa: E402
from krugate.budget import Budget  # noqa: E402
from krugate.contract import check_all  # noqa: E402
from krugate.deliverables import derive_deliverables  # noqa: E402
from krugate.digest import build_digest  # noqa: E402
from krugate.model import ModelClient  # noqa: E402
from krugate.planner import build_plan  # noqa: E402
from krugate.taskbridge import Cancelled, EvaluatorBridge  # noqa: E402
from krugate.units import UnitLedger  # noqa: E402

MAX_FRAME = 16 * 1024 * 1024
WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

SYSTEM_PROMPT = """You are the KruGate solver, an engineering agent. You work ONLY \
through JSON tool calls, one per message, in this exact shape:
{"tool": "exec", "command": "..."} | {"tool": "read_file", "path": "..."} |
{"tool": "write_file", "path": "...", "content_b64": "..."} |
{"tool": "http", "url": "...", "method": "POST", "headers": {}, "body_b64": "..."} |
{"tool": "lookup", "query": "..."} | {"tool": "register_unit", "name": "...", "value": 0, "unit": "m", "source": "..."} |
{"tool": "finish", "reason": "..."}
Rules: (1) The digest is your ground truth — a drawing line that a conflict-scan \
line contradicts is NOT governing; quote the governing line. (2) Register every \
quantity in the unit ledger BEFORE using it; unknown units are never guessed. \
(3) Write the ROUGH draft of every deliverable early, then improve it — never \
leave a deliverable unwritten at the end. (4) Never ask to verify your own work \
by re-reading it; the deterministic checkers do that. (5) When you call finish, \
the arbiter — not you — decides whether the task is done.
"""


def _ws_accept(conn: socket.socket) -> None:
    """Server-side RFC 6455 handshake (reads until blank line)."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = conn.recv(4096)
        if not chunk:
            raise RuntimeError("handshake: client closed")
        data += chunk
    key = None
    for line in data.decode("latin1").split("\r\n"):
        if line.lower().startswith("sec-websocket-key:"):
            key = line.split(":", 1)[1].strip()
    if not key:
        raise RuntimeError("handshake: no Sec-WebSocket-Key")
    import hashlib as _hl
    accept = base64.b64encode(
        _hl.sha1((key + WS_MAGIC).encode()).digest()).decode()
    conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  "Connection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())


def _recv_exact(conn: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise RuntimeError("connection closed mid-frame")
        buf += chunk
    return buf


def ws_recv_text(conn: socket.socket) -> str:
    """Read one text message (handles masking + fragmentation)."""
    fragments = []
    while True:
        b1, b2 = _recv_exact(conn, 2)
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        ln = b2 & 0x7F
        if ln == 126:
            ln = int.from_bytes(_recv_exact(conn, 2), "big")
        elif ln == 127:
            ln = int.from_bytes(_recv_exact(conn, 8), "big")
        if ln > MAX_FRAME:
            raise RuntimeError("frame exceeds 16 MiB cap")
        mask = _recv_exact(conn, 4) if masked else None
        payload = _recv_exact(conn, ln)
        if mask:
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
        if opcode == 0x8:
            raise RuntimeError("client sent close")
        if opcode == 0x9:  # ping -> pong (server frames are unmasked)
            conn.sendall(bytes([0x8A, 0x80]) + b"")
            continue
        fragments.append(payload)
        if fin:
            return b"".join(fragments).decode("utf-8", "replace")


def ws_send_text(conn: socket.socket, text: str) -> None:
    data = text.encode("utf-8")
    header = bytearray([0x81])
    if len(data) < 126:
        header.append(len(data))
    elif len(data) < 65536:
        header.append(126)
        header += len(data).to_bytes(2, "big")
    else:
        header.append(127)
        header += len(data).to_bytes(8, "big")
    conn.sendall(bytes(header) + data)


def fetch_task_folder(bridge, dest: str) -> list:
    """List + download the task workdir through the protocol into dest."""
    listing = bridge.exec("find . -type f -size -10M | sort | head -2000")
    out = listing.get("output", "") or ""
    relpaths = [ln.strip().lstrip("./") for ln in str(out).splitlines() if ln.strip()]
    fetched = []
    for rel in relpaths:
        got = bridge.read_file(rel)
        b64 = got.get("content_b64") or ""
        if not b64:
            continue
        full = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as fh:
            fh.write(base64.b64decode(b64))
        fetched.append(rel)
    return fetched


def _run_solver(messages, bridge, ledger, tmpdir, budget, model, model_name,
                deliverables, log, task_id, max_iters) -> None:
    """Bounded solver loop; also used for the post-checker repair pass."""
    for it in range(max_iters):
        if budget.exhausted():
            log(f"[{task_id}] budget exhausted at iter {it}")
            break
        _in0, _out0 = model.input_tokens, model.output_tokens
        reply = model.chat(messages)
        bridge.usage(model_name, model.input_tokens - _in0,
                     model.output_tokens - _out0)
        messages.append({"role": "assistant", "content": reply})
        try:
            action = json.loads(reply[reply.index("{"):reply.rindex("}") + 1])
        except ValueError:
            messages.append({"role": "user",
                             "content": "Reply with exactly one JSON tool call."})
            continue
        tool = action.get("tool")
        if tool == "finish":
            log(f"[{task_id}] solver finished: {action.get('reason')}")
            break
        result = _dispatch_tool(tool, action, bridge, ledger, tmpdir)
        messages.append({"role": "user", "content": f"TOOL {tool} RESULT:\n{result}"})
        if budget.draft_due():
            # Anti-stopping-early: the draft must exist by 25% of budget.
            missing = [p for p, _k, _r in deliverables
                       if not os.path.exists(os.path.join(tmpdir, p))]
            if missing:
                messages.append({"role": "user",
                                 "content": f"DRAFT DUE: these deliverables do not "
                                 f"exist yet and must be drafted NOW: {missing}"})


def run_task(task_msg: dict, bridge, log) -> dict:
    """One task end-to-end over the evaluator connection. Sends done itself."""
    task_id = task_msg.get("session") or "unknown-session"
    instruction = task_msg.get("instruction", "")
    workdir = task_msg.get("workdir", "/app")
    limits = task_msg.get("limits") or {}
    mcp_servers = task_msg.get("mcp_servers") or []
    timeout = limits.get("agent_timeout_sec")
    budget_s = float(os.environ.get("KRUGATE_TIME_BUDGET_S", "0")) or (
        float(timeout) if timeout else 1200.0)
    budget = Budget(total_s=budget_s)
    # kit sets MODEL_NAME=<id> (no provider prefix); MODEL_API is the full api
    model_name = (os.environ.get("MODEL_NAME") or os.environ.get("KRUGATE_MODEL")
                  or "gemini-4-hydrogen")
    log(f"[{task_id}] budget={budget.total_s:.0f}s model={model_name} "
        f"workdir={workdir} mcp={len(mcp_servers)}")
    tmpdir = tempfile.mkdtemp(prefix="krugate-task-")
    try:
        fetched = fetch_task_folder(bridge, tmpdir)
        log(f"[{task_id}] fetched {len(fetched)} files to {tmpdir}")
        # Protocol v1 has no deliverables field; derive the contract from
        # the instruction text (output-context filenames, minus inputs).
        deliverables = derive_deliverables(instruction, fetched, workdir)
        log(f"[{task_id}] deliverables={[p for p, _k, _r in deliverables]}")
        digest = build_digest(tmpdir)
        plan = build_plan(task_id, digest.render(), deliverables)
        ledger = UnitLedger()
        arbiter = Arbiter()
        model = ModelClient(model=model_name)

        mcp_note = ("\nMCP servers (reach via http tool): "
                    + json.dumps(mcp_servers)) if mcp_servers else ""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "TASK INSTRUCTION:\n" + instruction
             + f"\nWorkdir: {workdir}" + mcp_note
             + "\n\n" + digest.render() + "\n\n" + plan.render()},
        ]
        # Solver loop: text-JSON tool calls, clamped by budget + iteration cap.
        max_iters = int(os.environ.get("KRUGATE_MAX_ITERS", "120"))
        _run_solver(messages, bridge, ledger, tmpdir, budget, model,
                    model_name, deliverables, log, task_id, max_iters)
        # Deterministic verification (max 2 rounds; model never judges itself).
        for rnd in range(1, arbiter.max_verify_rounds + 1):
            # Solver writes land in the evaluator workdir via the bridge, so
            # re-fetch before checking — otherwise the checker grades the
            # stale pre-solver snapshot and repair can never pass.
            shutil.rmtree(tmpdir, ignore_errors=True)
            os.makedirs(tmpdir, exist_ok=True)
            fetched = fetch_task_folder(bridge, tmpdir)
            results = check_all(tmpdir, deliverables)
            problems = [p for r in results for p in r.problems]
            problems += ledger.check_done()
            snap = GateSnapshot(round_no=rnd,
                                gates_passed=len(results) - len([r for r in results if not r.ok]),
                                gates_total=max(1, len(results)),
                                problems=problems,
                                artifact_label=f"round-{rnd}")
            arbiter.record(snap)
            log(f"[{task_id}] verify round {rnd}: {snap.gates_passed}/{snap.gates_total} "
                f"gates, problems={problems}")
            if arbiter.decide(budget) != "verify":
                break
            messages.append({"role": "user",
                             "content": f"CHECKER REPORT round {rnd} (fix these, do not "
                             f"re-read your own work to judge it):\n" + "\n".join(problems)})
            # One bounded repair pass, then the next round re-fetches and
            # re-checks the repaired artifact. The arbiter keeps the best
            # snapshot across rounds either way.
            repair_iters = int(os.environ.get("KRUGATE_REPAIR_ITERS", "20"))
            log(f"[{task_id}] repair pass after round {rnd}: "
                f"up to {repair_iters} iters")
            _run_solver(messages, bridge, ledger, tmpdir, budget, model,
                        model_name, deliverables, log, task_id, repair_iters)
        log(f"[{task_id}] {arbiter.final_label()}")
        bridge.done(f"KruGate finished ({arbiter.final_label()}). "
                    f"Fetched {len(fetched)} task files; solver made "
                    f"{model.calls} model calls. Deliverables are in {workdir}.")
        return {"task_id": task_id, "fetched": len(fetched),
                "model_calls": model.calls,
                "input_tokens": model.input_tokens,
                "output_tokens": model.output_tokens,
                "verdict": arbiter.final_label()}
    finally:
        pass  # connection owned by main(); done/error already sent


def _dispatch_tool(tool, action, bridge, ledger, tmpdir) -> str:
    if tool == "exec":
        return json.dumps(bridge.exec(action.get("command", "")))
    if tool == "read_file":
        res = bridge.read_file(action.get("path", ""))
        try:
            raw = base64.b64decode(res.get("content_b64") or "")
            res = dict(res, content_text=raw.decode("utf-8", "replace")[:20000])
            if len(raw) <= 20000:
                res.pop("content_b64", None)
        except Exception:
            pass
        return json.dumps(res)
    if tool == "write_file":
        return json.dumps(bridge.write_file(
            action.get("path", ""),
            action.get("content_b64") or action.get("content_base64", "")))
    if tool == "http":
        res = bridge.http(action.get("url", ""), action.get("method", "POST"),
                          action.get("headers") or {}, action.get("body_b64", ""))
        # decode body for the model: MCP replies are JSON/SSE text, useless as b64
        try:
            res = dict(res, body_text=base64.b64decode(
                res.get("body_b64") or "").decode("utf-8", "replace")[:20000])
            res.pop("body_b64", None)
        except Exception:
            pass
        return json.dumps(res)
    if tool == "lookup":
        from krugate.lookup import BM25Index
        idx = BM25Index(tmpdir)
        hits = idx.search(action.get("query", ""), top_k=5)
        return "\n".join(f"[{s}] {score:.2f} {para}" for score, s, para in hits) or "no hits"
    if tool == "register_unit":
        ok = ledger.register(action.get("name", "?"), float(action.get("value", 0)),
                             action.get("unit", ""), action.get("source", ""),
                             action.get("used_in", ""))
        return "registered" if ok else f"REJECTED: {ledger.contradictions + ledger.unverified}"
    return f"unknown tool: {tool}"


def main() -> int:
    port = int(os.environ.get("PORT", "8765"))  # kit protocol.PORT
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("0.0.0.0", port))
    srv.listen(5)
    print(f"KruGate listening on 0.0.0.0:{port}", flush=True)

    def log(msg: str) -> None:
        print(msg, flush=True)

    while True:
        conn, _addr = srv.accept()
        bridge = EvaluatorBridge(lambda t: ws_send_text(conn, t),
                                 lambda: ws_recv_text(conn))
        try:
            _ws_accept(conn)
            task_msg = json.loads(ws_recv_text(conn))
            summary = run_task(task_msg, bridge, log)
            log(f"task summary: {summary}")
        except Cancelled as exc:
            log(f"cancelled: {exc}")
            try:
                bridge.done("Time is up; deliverables written so far are in "
                            "the workdir.")
            except OSError:
                pass
        except Exception as exc:  # keep serving the next task
            log(f"task failed: {exc!r}")
            try:
                bridge.error(repr(exc))
            except OSError:
                pass
        finally:
            try:
                conn.close()
            except OSError:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
