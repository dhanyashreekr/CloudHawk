import os
import sys

os.environ["ADMIN_TOKEN"] = "tok"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient  # noqa: E402

import app as wl  # noqa: E402

H = {"X-Admin-Token": "tok"}


def client():
    wl.sim.update({"cpu": (0.0, 0.0), "mem": (0.0, 0.0), "lat": (0.0, 0.0), "hung": (False, 0.0), "ramp": None})
    return TestClient(wl.app)


def test_admin_requires_token():
    c = client()
    assert c.post("/admin/cpu", json={"level": 10}).status_code == 401
    assert c.post("/admin/cpu", json={"level": 10}, headers={"X-Admin-Token": "bad"}).status_code == 401


def test_limits_are_capped():
    c = client()
    s = c.post("/admin/cpu", json={"level": 100, "duration": 99999}, headers=H).json()
    assert s["cpu"] == wl.MAX_CPU_LEVEL
    assert wl.sim["cpu"][1] - __import__("time").time() <= wl.MAX_DURATION + 1
    assert c.post("/admin/cpu", json={"level": 500}, headers=H).status_code == 422


def test_failure_and_recover():
    c = client()
    assert c.get("/health").status_code == 200
    c.post("/admin/fail", json={"duration": 30}, headers=H)
    assert c.get("/health").status_code == 503
    assert "cloudhawk_available 0.0" in c.get("/metrics").text
    c.post("/admin/recover", headers=H)
    assert c.get("/health").status_code == 200


def test_metrics_exposed_and_latency_injection():
    c = client()
    body = c.get("/metrics").text
    for name in ("cloudhawk_cpu_usage_percent", "cloudhawk_memory_usage_percent", "cloudhawk_response_time_ms"):
        assert name in body
    c.post("/admin/latency", json={"ms": 700, "duration": 20}, headers=H)
    assert wl.snapshot()["sim_latency_ms"] == 700


def test_ramp_ends_in_failure():
    c = client()
    wl.sim["ramp"] = {"start": __import__("time").time() - 200, "duration": 100, "fail": True}
    assert wl.effective()["hung"] is True
    c.post("/admin/recover", headers=H)
    assert wl.effective()["hung"] is False
