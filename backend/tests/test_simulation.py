import pytest

from app.core.config import get_settings
from app.deps import deps
from app.database.session import SessionLocal
from app.models import Service


@pytest.fixture
def sim(client, monkeypatch):
    monkeypatch.setenv("MONITORED_TARGETS", "demo-workload|cloudhawk-demo-workload|http://wl:8080")
    get_settings.cache_clear()
    calls = []

    async def admin(target, path, body=None, method="POST"):
        calls.append((target.name, path, body))
        return {"ok": True}

    saved = deps.admin_call
    deps.admin_call = admin
    from app.api.routes import simulation
    simulation._calls.clear()
    with SessionLocal() as db:
        db.add_all([Service(service_name="demo-workload", container_id="c1"), Service(service_name="postgres", container_id="c2")])
        db.commit()
    ids = {s["service_name"]: s["id"] for s in client.get("/api/v1/services").json()}
    yield client, ids, calls
    deps.admin_call = saved
    get_settings.cache_clear()


def test_commands_reach_allowlisted_workload(sim):
    client, ids, calls = sim
    assert client.post("/api/v1/simulation/cpu-load", json={"service_id": ids["demo-workload"], "level": 40, "duration": 30}).status_code == 200
    assert client.post("/api/v1/simulation/latency", json={"service_id": ids["demo-workload"], "ms": 500}).status_code == 200
    assert client.post("/api/v1/simulation/failure", json={"service_id": ids["demo-workload"]}).status_code == 200
    assert client.post("/api/v1/simulation/recovery", json={"service_id": ids["demo-workload"]}).status_code == 200
    assert [c[1] for c in calls] == ["/admin/cpu", "/admin/latency", "/admin/fail", "/admin/recover"]


def test_non_allowlisted_service_is_refused(sim):
    client, ids, calls = sim
    r = client.post("/api/v1/simulation/failure", json={"service_id": ids["postgres"]})
    assert r.status_code == 403 and calls == []


def test_unknown_service_and_bad_values_rejected(sim):
    client, ids, calls = sim
    assert client.post("/api/v1/simulation/recovery", json={"service_id": 9999}).status_code == 404
    assert client.post("/api/v1/simulation/cpu-load", json={"service_id": ids["demo-workload"], "level": 500}).status_code == 422
    assert client.post("/api/v1/simulation/failure", json={"service_id": ids["demo-workload"], "duration": 99999}).status_code == 422
    assert calls == []


def test_workload_unreachable_gives_502(sim):
    client, ids, _ = sim

    async def down(*a, **k):
        raise ConnectionError("nope")

    deps.admin_call = down
    assert client.post("/api/v1/simulation/recovery", json={"service_id": ids["demo-workload"]}).status_code == 502


def test_rate_limit(sim):
    client, ids, _ = sim
    codes = [client.post("/api/v1/simulation/recovery", json={"service_id": ids["demo-workload"]}).status_code for _ in range(32)]
    assert codes.count(200) == 30 and codes[-1] == 429
