"""taskbridge.py — minimal stdlib WebSocket client for the PLE protocol.

The PLE evaluator speaks WebSocket: JSON UTF-8 frames, max 16 MiB/frame,
max 8 concurrent requests. Messages: `exec` (run a shell command in the
task container), `read_file`, `write_file`, `http` (to the task-local MCP
servers), `done`.

No third-party `websockets` package is used on purpose: KruGate is
stdlib-only so the 30-minute debian:bookworm build cannot fail on a pip
download. This client implements the RFC 6455 subset the protocol needs:
HTTP Upgrade handshake, masked client text frames, fragmented-message
reassembly, ping/pong, close. It is deliberately blocking + threaded
(one reader thread), which is enough for 8 concurrent requests.

Tested locally against the loopback echo server in tests/test_taskbridge.py.

Protocol v1 verified against ple/docs/protocol.md + ple/kit/protocol.py
(9 Dec 2026): there is NO task-container URL. The evaluator connects to the
harness, sends one `task` frame, and executes the requests the harness sends
BACK over the same connection. `EvaluatorBridge` below is that same-connection
bridge used by serve.py; `TaskBridge` (client) is kept only for loopback
tests. Result fields: exec -> exit_code/output/truncated/timed_out;
read_file -> ok/content_b64/size/truncated; write_file -> ok/size;
http -> ok/status/headers/body_b64/truncated. Finishing is a one-way
{"type": "done", "final_message": ...} frame.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import urllib.parse

MAX_FRAME = 16 * 1024 * 1024  # 16 MiB per the protocol spec
WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class ProtocolError(RuntimeError):
    pass


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ProtocolError("connection closed mid-frame")
        buf += chunk
    return buf


class TaskBridge:
    """Blocking WebSocket client speaking the PLE task protocol."""

    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self.sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._next_id = 1
        self._pending: dict = {}
        self._pending_lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._closed = False

    # -- handshake ------------------------------------------------------
    def connect(self) -> None:
        u = urllib.parse.urlparse(self.url)
        host, port = u.hostname, u.port or (443 if u.scheme == "wss" else 80)
        if u.scheme == "wss":
            raise ProtocolError("wss (TLS) is not supported by the stdlib "
                                "bridge; the evaluator uses ws:// on localhost")
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {u.path or '/'}?{u.query}\r\n" if u.query else
               f"GET {u.path or '/'}\r\n")
        req += (f"Host: {host}:{port}\r\nUpgrade: websocket\r\n"
                f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
                f"Sec-WebSocket-Version: 13\r\n\r\n")
        self.sock = socket.create_connection((host, port), timeout=self.timeout)
        self.sock.sendall(req.encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ProtocolError("handshake: connection closed")
            resp += chunk
        head = resp.split(b"\r\n", 1)[0].decode("latin1")
        if "101" not in head:
            raise ProtocolError(f"handshake failed: {head}")
        accept = base64.b64encode(
            hashlib.sha1((key + WS_MAGIC).encode()).digest()).decode()
        if accept.encode() not in resp:
            raise ProtocolError("handshake: bad Sec-WebSocket-Accept")
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    # -- framing --------------------------------------------------------
    def _send_frame(self, opcode: int, payload: bytes) -> None:
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        n = len(payload)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        with self._lock:
            assert self.sock is not None
            self.sock.sendall(bytes(header) + masked)

    def send_text(self, text: str) -> None:
        data = text.encode("utf-8")
        if len(data) > MAX_FRAME:
            raise ProtocolError(f"frame {len(data)} bytes exceeds 16 MiB cap")
        self._send_frame(0x1, data)

    def _read_loop(self) -> None:
        assert self.sock is not None
        buf = b""
        fragments: list = []
        try:
            while not self._closed:
                b1, b2 = _recv_exact(self.sock, 2)
                fin = bool(b1 & 0x80)
                opcode = b1 & 0x0F
                masked = bool(b2 & 0x80)
                ln = b2 & 0x7F
                if ln == 126:
                    ln = struct.unpack(">H", _recv_exact(self.sock, 2))[0]
                elif ln == 127:
                    ln = struct.unpack(">Q", _recv_exact(self.sock, 8))[0]
                if ln > MAX_FRAME:
                    raise ProtocolError("incoming frame exceeds 16 MiB cap")
                if masked:
                    mask = _recv_exact(self.sock, 4)
                payload = _recv_exact(self.sock, ln)
                if masked:
                    payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
                if opcode == 0x9:  # ping -> pong
                    self._send_frame(0xA, payload)
                    continue
                if opcode == 0x8:  # close
                    self.close()
                    return
                if opcode in (0x1, 0x0):  # text / continuation
                    fragments.append(payload)
                    if fin:
                        msg = b"".join(fragments).decode("utf-8", "replace")
                        fragments = []
                        self._dispatch(msg)
        except (OSError, ProtocolError):
            self._closed = True

    def _dispatch(self, msg: str) -> None:
        try:
            data = json.loads(msg)
        except ValueError:
            return
        rid = data.get("id")
        if rid is not None:
            with self._pending_lock:
                ev = self._pending.pop(str(rid), None)
            if ev is not None:
                ev["result"] = data
                ev["event"].set()

    # -- protocol -------------------------------------------------------
    def request(self, payload: dict, timeout: float = 300.0) -> dict:
        """Send one protocol message and wait for the matching `id` reply."""
        with self._pending_lock:
            rid = self._next_id
            self._next_id += 1
        payload = dict(payload, id=str(rid))
        ev = {"event": threading.Event(), "result": None}
        with self._pending_lock:
            self._pending[str(rid)] = ev
        self.send_text(json.dumps(payload))
        if not ev["event"].wait(timeout):
            with self._pending_lock:
                self._pending.pop(str(rid), None)
            raise ProtocolError(f"request {rid} timed out after {timeout}s")
        return ev["result"]

    def exec(self, command: str, timeout: float = 300.0) -> dict:
        return self.request({"type": "exec", "command": command,
                             "timeout_sec": int(timeout)}, timeout)

    def read_file(self, path: str, timeout: float = 60.0) -> dict:
        return self.request({"type": "read_file", "path": path}, timeout)

    def write_file(self, path: str, content_b64: str, timeout: float = 60.0) -> dict:
        return self.request({"type": "write_file", "path": path,
                             "content_b64": content_b64}, timeout)

    def http(self, url: str, method: str = "POST", body_b64: str = "",
             headers: dict | None = None, timeout: float = 60.0) -> dict:
        return self.request({"type": "http", "url": url, "method": method,
                             "headers": headers or {}, "body_b64": body_b64}, timeout)

    def done(self, final_message: str = "") -> None:
        self.send_text(json.dumps({"type": "done", "final_message": final_message}))

    def close(self) -> None:
        self._closed = True
        if self.sock is not None:
            try:
                self._send_frame(0x8, b"")
            except OSError:
                pass
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class Cancelled(RuntimeError):
    """Evaluator sent {"type": "cancel"} (agent_timeout_sec expired)."""


class EvaluatorBridge:
    """Protocol-v1 requests over the evaluator's own WebSocket connection.

    send_text/recv_text are the server-side framing functions from serve.py.
    One request at a time (protocol allows 8 in flight; sequential is enough
    for the solver loop and keeps cancel handling exact).
    """

    def __init__(self, send_text, recv_text):
        self._send = send_text
        self._recv = recv_text
        self._next_id = 1
        self.cancelled = False

    def _frame(self, payload: dict) -> None:
        self._send(json.dumps(payload))

    def request(self, payload: dict) -> dict:
        rid = str(self._next_id)
        self._next_id += 1
        self._frame(dict(payload, id=rid))
        while True:
            msg = json.loads(self._recv())
            if msg.get("type") == "cancel":
                self.cancelled = True
                raise Cancelled(msg.get("reason", "cancelled"))
            if msg.get("type") == "result" and msg.get("id") == rid:
                return msg
            # unknown one-way frame: ignore, keep waiting for our result

    def exec(self, command: str, timeout_sec: int = 120) -> dict:
        return self.request({"type": "exec", "command": command,
                             "timeout_sec": timeout_sec})

    def read_file(self, path: str) -> dict:
        return self.request({"type": "read_file", "path": path})

    def write_file(self, path: str, content_b64: str, append: bool = False) -> dict:
        return self.request({"type": "write_file", "path": path,
                             "content_b64": content_b64, "append": append})

    def http(self, url: str, method: str = "POST", headers: dict | None = None,
             body_b64: str = "", timeout_sec: int = 120) -> dict:
        return self.request({"type": "http", "url": url, "method": method,
                             "headers": headers or {}, "body_b64": body_b64,
                             "timeout_sec": timeout_sec})

    def log(self, text: str) -> None:
        self._frame({"type": "log", "text": text[:20000]})

    def usage(self, model: str, input_tokens: int, output_tokens: int) -> None:
        self._frame({"type": "usage", "model": model,
                     "input_tokens": int(input_tokens),
                     "output_tokens": int(output_tokens)})

    def done(self, final_message: str) -> None:
        self._frame({"type": "done", "final_message": final_message})

    def error(self, message: str) -> None:
        self._frame({"type": "error", "message": message})

    def close(self) -> None:  # connection owned by serve.py main loop
        pass
