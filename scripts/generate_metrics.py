"""Send SIMULATED metrics to a running CloudHawk backend (no extra packages needed).

Usage:  python scripts/generate_metrics.py [--url http://localhost:8000] [--interval 5] [--count 0]
        --count 0 means run until Ctrl+C.
These readings are generated, not measured. Real collection arrives in Milestone 3.
"""
import argparse
import json
import math
import random
import time
import urllib.error
import urllib.request

SERVICES = ["demo-workload", "api-gateway", "cache", "auth-service"]


def post(url: str, body: dict) -> dict:
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--interval", type=float, default=5)
    ap.add_argument("--count", type=int, default=0)
    a = ap.parse_args()
    i = 0
    while a.count == 0 or i < a.count:
        for n, name in enumerate(SERVICES):
            body = {
                "service_name": name,
                "cpu_usage": round(min(99, max(2, 35 + 12 * math.sin(i / 8 + n) + random.uniform(-3, 3))), 1),
                "memory_usage": round(min(99, max(2, 50 + 5 * math.sin(i / 15 + n) + random.uniform(-1, 1))), 1),
                "network_in": round(random.uniform(20, 80), 1),
                "network_out": round(random.uniform(10, 50), 1),
                "disk_usage": 45 + n * 5,
                "response_time": round(max(1, 100 + 30 * math.sin(i / 6 + n) + random.uniform(-10, 10)), 1),
                "error_rate": round(random.uniform(0, 1), 2),
            }
            try:
                res = post(f"{a.url}/api/v1/metrics/ingest", body)
                print(f"{name:14} cpu={body['cpu_usage']:5} -> {res['service_status']}")
            except (urllib.error.URLError, OSError) as exc:
                print(f"{name}: backend unreachable ({exc})")
        i += 1
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
