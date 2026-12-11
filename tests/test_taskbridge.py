"""Loopback test for krugate.taskbridge (stdlib WebSocket client).

A tiny echo server (raw sockets, server-side framing) runs on localhost:
it completes the handshake, echoes each text frame back with the same `id`,
and answers pings. The client must round-trip an `exec` request through it.
This proves the framing/handshake code — it does NOT prove the real PLE
evaluator speaks the same field names (see BLOCKERS.md).
"""

import base64
import hashlib
import json
import os
import socket
import struct
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from krugate.taskbridge import TaskBridge

MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _recv_exact(conn, n):
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            raise RuntimeError("closed")
        buf += chunk
    return buf


def _send_server_text(conn, text):
    data = text.encode()
    header = bytearray([0x81])
    if len(data) < 126:
        header.append(len(data))
    elif len(data) < 65536:
        header.append(126)
        header += struct.pack(">H", len(data))
    else:
        header.append(127)
        header += struct.pack(">Q", len(data))
    conn.sendall(bytes(header) + data)


def _echo_server(port_holder, stop):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    port_holder.append(srv.getsockname()[1])
    conn, _ = srv.accept()
    data = b""
    while b"\r\n\r\n" not in data:
        data += conn.recv(4096)
    key = [ln.split(":", 1)[1].strip() for ln in data.decode("latin1").split("\r\n")
           if ln.lower().startswith("sec-websocket-key:")][0]
    accept = base64.b64encode(hashlib.sha1((key + MAGIC).encode()).digest()).decode()
    conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                  "Connection: Upgrade\r\n"
                  f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
    try:
        while not stop.is_set():
            conn.settimeout(2.0)
            try:
                b1, b2 = _recv_exact(conn, 2)
            except (socket.timeout, RuntimeError):
                continue
            if (b1 & 0x0F) == 0x8:  # client close frame — clean shutdown
                break
            ln = b2 & 0x7F
            if ln == 126:
                ln = struct.unpack(">H", _recv_exact(conn, 2))[0]
            elif ln == 127:
                ln = struct.unpack(">Q", _recv_exact(conn, 8))[0]
            mask = _recv_exact(conn, 4)
            payload = _recv_exact(conn, ln)
            payload = bytes(c ^ mask[i % 4] for i, c in enumerate(payload))
            msg = json.loads(payload.decode())
            msg["result"] = "echo-ok"
            _send_server_text(conn, json.dumps(msg))
    finally:
        conn.close()
        srv.close()


class TestTaskBridge(unittest.TestCase):
    def test_exec_roundtrip(self):
        port_holder, stop = [], threading.Event()
        t = threading.Thread(target=_echo_server, args=(port_holder, stop), daemon=True)
        t.start()
        import time
        for _ in range(50):
            if port_holder:
                break
            time.sleep(0.05)
        self.assertTrue(port_holder, "echo server did not start")
        bridge = TaskBridge(f"ws://127.0.0.1:{port_holder[0]}/task")
        try:
            bridge.connect()
            res = bridge.exec("echo hi", timeout=10)
            self.assertEqual(res.get("type"), "exec")
            self.assertEqual(res.get("result"), "echo-ok")
            self.assertIn("id", res)
        finally:
            stop.set()
            bridge.close()
            t.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
