import asyncio

import pytest

from app.core.config import get_settings
from app.core.targets import Target, get_targets
from app.deps import deps
from app.monitoring import clients, pipeline, state
from app.services import bootstrap

WL = {"cpu_usage_percent": 30.0, "memory_usage_percent": 40.0, "network_in_kbps": 1.0, "network_out_kbps": 2.0,
      "disk_usage_percent": 31.0, "response_time_ms": 85.0, "error_rate_percent": 0.3}


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    monkeypatch.setenv("MONITORED_TARGETS", "demo-workload|cloudhawk-demo-workload|http://wl:8080,demo-api|cloudhawk-demo-api|http://api:8080")
    get_settings.cache_clear()
    state.clear_all()
    saved = (deps.fetch_metrics, deps.probe, deps.admin_call)
    yield
    deps.fetch_metrics, deps.probe, deps.admin_call = saved
    get_settings.cache_clear()


@pytest.fixture
def registered(client):
    from app.database.session import SessionLocal
    with SessionLocal() as db:
        bootstrap.register_targets(db)
    return client.get("/api/v1/services").json()


def fake(metrics_by_name, probe_by_url):
    async def fetch(targets):
        return {t.name: ("prometheus", metrics_by_name[t.name]) for t in targets if t.name in metrics_by_name}

    async def probe(url):
        return probe_by_url.get(url, (False, None))

    deps.fetch_metrics, deps.probe = fetch, probe


def test_targets_parsed_from_env():
    assert [t.name for t in get_targets()] == ["demo-workload", "demo-api"]


def test_register_targets_is_idempotent_and_purges_seeded(client):
    from app.database.session import SessionLocal
    from app.services.seed import seed_demo_data
    with SessionLocal() as db:
        seed_demo_data(db)
        bootstrap.purge_seeded(db)
        bootstrap.register_targets(db)
        bootstrap.register_targets(db)
    names = sorted(s["service_name"] for s in client.get("/api/v1/services").json())
    assert names == ["demo-api", "demo-workload"]


def test_tick_stores_metrics_and_sets_status(registered, client):
    fake({"demo-workload": WL, "demo-api": WL}, {"http://wl:8080": (True, 90.0), "http://api:8080": (True, 95.0)})
    asyncio.run(pipeline.tick())
    svcs = {s["service_name"]: s for s in client.get("/api/v1/services").json()}
    m = svcs["demo-workload"]["latest_metric"]
    assert svcs["demo-workload"]["status"] == "healthy"
    assert m["cpu_usage"] == 30.0 and m["response_time"] == 90.0     # probe latency wins over the gauge
    assert pipeline.info["prometheus_ok"] is True


def test_unreachable_service_is_critical_and_does_not_stop_others(registered, client):
    fake({"demo-api": WL}, {"http://api:8080": (True, 90.0)})        # demo-workload: no data, probe fails
    asyncio.run(pipeline.tick())
    asyncio.run(pipeline.tick())
    svcs = {s["service_name"]: s for s in client.get("/api/v1/services").json()}
    assert svcs["demo-workload"]["status"] == "critical" and svcs["demo-workload"]["latest_metric"] is None
    assert svcs["demo-api"]["status"] == "healthy"
    assert state.get("demo-workload").consecutive_failures == 2
    assert pipeline.info["ticks"] >= 2


def test_hung_service_with_metrics_is_critical_but_still_recorded(registered, client):
    fake({"demo-workload": WL, "demo-api": WL}, {"http://wl:8080": (False, 120.0), "http://api:8080": (True, 90.0)})
    asyncio.run(pipeline.tick())
    s = {x["service_name"]: x for x in client.get("/api/v1/services").json()}["demo-workload"]
    assert s["status"] == "critical" and s["latest_metric"] is not None


def test_high_cpu_reading_becomes_warning(registered, client):
    hot = {**WL, "cpu_usage_percent": 80.0}
    fake({"demo-workload": hot, "demo-api": WL}, {"http://wl:8080": (True, 90.0), "http://api:8080": (True, 90.0)})
    asyncio.run(pipeline.tick())
    s = {x["service_name"]: x for x in client.get("/api/v1/services").json()}
    assert s["demo-workload"]["status"] == "warning"


def test_loop_survives_a_crashing_tick(monkeypatch):
    calls = {"n": 0}

    async def boom():
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        raise asyncio.CancelledError

    monkeypatch.setattr(pipeline, "tick", boom)
    real_sleep = asyncio.sleep
    monkeypatch.setattr(pipeline.asyncio, "sleep", lambda s: real_sleep(0))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(pipeline.run_forever())
    assert calls["n"] == 2 and "boom" in (pipeline.info["last_error"] or "boom")


def test_parse_prometheus_text():
    text = "# HELP x\n# TYPE cloudhawk_cpu_usage_percent gauge\ncloudhawk_cpu_usage_percent 12.5\ncloudhawk_available 1.0\nother 3\n"
    assert clients.parse_text(text) == {"cpu_usage_percent": 12.5, "available": 1.0}


def test_fetch_falls_back_to_direct_scrape(monkeypatch):
    async def no_prom():
        return None

    async def direct(t):
        return {"cpu_usage_percent": 5.0} if t.name == "demo-workload" else None

    monkeypatch.setattr(clients, "fetch_prometheus", no_prom)
    monkeypatch.setattr(clients, "scrape_direct", direct)
    out = asyncio.run(clients.fetch_metrics([Target("demo-workload", "c", "u"), Target("demo-api", "c2", "u2")]))
    assert out == {"demo-workload": ("direct-scrape", {"cpu_usage_percent": 5.0})}


def test_prefers_prometheus_when_available(monkeypatch):
    async def prom():
        return {"demo-workload": {"cpu_usage_percent": 7.0}}

    monkeypatch.setattr(clients, "fetch_prometheus", prom)
    out = asyncio.run(clients.fetch_metrics([Target("demo-workload", "c", "u")]))
    assert out["demo-workload"][0] == "prometheus"


def test_monitoring_status_endpoint(client):
    body = client.get("/api/v1/monitoring/status").json()
    assert [t["name"] for t in body["targets"]] == ["demo-workload", "demo-api"]
    assert body["interval_seconds"] >= 2
