#!/usr/bin/env python3
"""End-to-end smoke test for a RUNNING CloudHawk stack (Milestone 9). Standard library only.

    docker compose up --build -d
    python scripts/smoke_test.py                       # read-only checks (about a minute)
    python scripts/smoke_test.py --simulate            # also injects a demo failure and waits for the incident
    python scripts/smoke_test.py --base http://localhost:8000

Checks, in order: API health and database, both demo services registered, the collector produces data,
AI predictions exist, the WebSocket says hello and pushes a live `tick`, and (with --simulate) a failure
becomes an incident and a reset closes it. Exit code 0 = all passed, 1 = something failed.
Only http:// is supported (the Docker stack serves plain http on localhost).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import socket
import struct
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlparse

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
results: list[tuple[str, bool, str]] = []


def call(base: str, method: str, path: str, body: dict | None = None, timeout: float = 10):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + "/api/v1" + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b"null")


def wait_for(fn, seconds: float, every: float = 3.0):
    """Call fn until it returns something truthy; return it, or None after `seconds`."""
    end = time.time() + seconds
    while True:
        try:
            v = fn()
            if v:
                return v
        except (urllib.error.URLError, OSError, ValueError):
            pass
        if time.time() >= end:
            return None
        time.sleep(every)


def check(name: str, ok: bool, detail: str = "") -> bool:
    results.append((name, ok, detail))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""), flush=True)
    return ok


# ---------------------------------------------------------------- minimal WebSocket client (RFC 6455, receive only)
def _read_exact(sock: socket.socket, n: int) -> bytes:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("connection closed")
        buf += chunk
    return buf


def ws_messages(base: str, seconds: float):
    """Yield decoded JSON messages from /api/v1/ws for up to `seconds`."""
    u = urlparse(base)
    key = base64.b64encode(b"cloudhawk-smoke!").decode()
    sock = socket.create_connection((u.hostname, u.port or 80), timeout=5)
    try:
        sock.sendall((f"GET /api/v1/ws HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nOrigin: {u.scheme}://{u.netloc}\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += _read_exact(sock, 1)
        status = head.split(b"\r\n", 1)[0].decode()
        if " 101 " not in status:
            raise ConnectionError(f"handshake refused: {status}")
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        if accept.lower() not in head.decode().lower():
            raise ConnectionError("bad Sec-WebSocket-Accept")
        end = time.time() + seconds
        while time.time() < end:
            sock.settimeout(max(0.5, end - time.time()))
            b1, b2 = _read_exact(sock, 2)
            opcode, length = b1 & 0x0F, b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", _read_exact(sock, 2))[0]
            elif length == 127:
                length = struct.unpack(">Q", _read_exact(sock, 8))[0]
            payload = _read_exact(sock, length)            # server frames are never masked
            if opcode == 8:
                return
            if opcode == 1:
                yield json.loads(payload.decode())
    except socket.timeout:
        return
    finally:
        sock.close()


# ---------------------------------------------------------------- the checks
def run(base: str, simulate: bool) -> None:
    print(f"CloudHawk smoke test against {base}\n")

    h = wait_for(lambda: call(base, "GET", "/health"), 60)
    if not check("API health endpoint answers", bool(h), (h or {}).get("version", "")):
        return
    ready = call(base, "GET", "/health/ready")
    check("database is reachable", ready.get("database") == "ok", str(ready))

    def two_services():
        names = {s["service_name"] for s in call(base, "GET", "/services")}
        return names if {"demo-workload", "demo-api"} <= names else None
    names = wait_for(two_services, 60)
    check("both demo services are registered", bool(names), ", ".join(sorted(names or [])))
    if not names:
        return

    mon = wait_for(lambda: (m := call(base, "GET", "/monitoring/status")) and m["ticks"] > 0 and m, 90)
    check("collector has completed a tick", bool(mon), f"{mon['ticks']} ticks, source ok" if mon else "no tick in 90 s")

    def have_metrics():
        s = {x["service_name"]: x for x in call(base, "GET", "/services")}
        return all(s[n]["latest_metric"] for n in ("demo-workload", "demo-api")) and s
    svcs = wait_for(have_metrics, 60)
    check("both services have stored metrics", bool(svcs))
    if svcs:
        cpu = svcs["demo-workload"]["latest_metric"]["cpu_usage"]
        check("demo-workload CPU reading is plausible (0-100 %)", 0 <= cpu <= 100, f"{cpu:.1f} %")

    preds = wait_for(lambda: call(base, "GET", "/predictions/latest"), 120)
    check("AI predictions are being produced", bool(preds), f"{len(preds)} services scored" if preds else "none in 120 s")
    if preds:
        check("risk scores are within 0-100", all(0 <= p["risk_score"] <= 100 for p in preds))

    ov = call(base, "GET", "/overview/summary")
    check("overview reports both services", ov["summary"]["total_services"] >= 2, f"health score {ov['summary']['health_score']}")

    try:
        interval = max(5, call(base, "GET", "/settings")["collection_interval_seconds"])
        seen = [m["type"] for m in ws_messages(base, interval * 3 + 10) if m["type"] in ("hello", "tick")]
        check("WebSocket accepts the connection and says hello", "hello" in seen)
        check("WebSocket pushes a live tick", "tick" in seen, f"within {interval * 3 + 10} s")
    except (ConnectionError, OSError, ValueError) as exc:
        check("WebSocket accepts the connection and says hello", False, str(exc))

    if not simulate:
        print("\n(skipping the failure drill; add --simulate to run it)")
        return
    sid = {s["service_name"]: s["id"] for s in call(base, "GET", "/services")}["demo-workload"]
    before = {i["id"] for i in call(base, "GET", "/incidents")}
    call(base, "POST", "/simulation/failure", {"service_id": sid, "duration": 120})
    new = wait_for(lambda: [i for i in call(base, "GET", "/incidents?status=OPEN") if i["id"] not in before], 150)
    check("a simulated failure opens an incident", bool(new), new[0]["incident_type"] if new else "none in 150 s")
    r = call(base, "POST", "/simulation/reset", {})
    check("demo reset succeeds", all(t["reset"] for t in r["targets"]), f"{r['incidents_closed']} incident(s) closed")
    open_now = [i for i in call(base, "GET", "/incidents?status=OPEN") if i["id"] not in before]
    check("no new incident is left open after the reset", not open_now)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", default="http://localhost:3000", help="frontend (nginx) or backend URL")
    ap.add_argument("--simulate", action="store_true", help="also inject a demo failure and wait for the incident")
    a = ap.parse_args()
    try:
        run(a.base.rstrip("/"), a.simulate)
    except urllib.error.HTTPError as exc:
        check("request succeeded", False, f"HTTP {exc.code} {exc.url}")
    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n{passed}/{len(results)} checks passed")
    return 0 if results and passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
