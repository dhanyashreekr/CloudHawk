import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import get_settings
from app.deps import deps
from app.monitoring import pipeline, state
from app.services import bootstrap

WL = {"cpu_usage_percent": 28.0, "memory_usage_percent": 35.0, "network_in_kbps": 1.0, "network_out_kbps": 1.0,
      "disk_usage_percent": 30.0, "response_time_ms": 90.0, "error_rate_percent": 0.3}


@pytest.fixture
def svc(client, models):
    r = client.post("/api/v1/services", json={"service_name": "demo-workload", "container_id": "c1"})
    state.clear_all()
    return r.json()


def feed(client, n, **over):
    now = datetime.now(timezone.utc)
    for i in range(n):
        body = {"service_name": "demo-workload", "cpu_usage": 28, "memory_usage": 35, "disk_usage": 30,
                "response_time": 90, "error_rate": 0.3, "timestamp": (now - timedelta(seconds=(n - i) * 10)).isoformat()}
        for k, v in over.items():
            body[k] = v(i) if callable(v) else v
        assert client.post("/api/v1/metrics/ingest", json=body).status_code == 201


def test_model_status_and_evaluation(client, models):
    s = client.get("/api/v1/predictions/model-status").json()
    assert s["ready"] and "synthetic" in s["data_source"] and "uncalibrated" in s["disclaimer"]
    e = client.get("/api/v1/predictions/evaluation").json()
    assert e["risk_model"]["metrics"]["confusion_matrix"]


def test_analyze_needs_history_then_scores(client, svc):
    assert client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).status_code == 409
    feed(client, 12)
    r = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]})
    assert r.status_code == 200
    body = r.json()
    assert body["risk_level"] == "LOW" and body["model_version"] and body["suggested_action"]
    assert client.get("/api/v1/predictions").json() == []                    # analyze does not store


def test_degrading_metrics_raise_risk(client, svc):
    feed(client, 12)
    low = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()["risk_score"]
    feed(client, 12, cpu_usage=lambda i: 30 + i * 4.5, memory_usage=lambda i: 36 + i * 3.5, response_time=lambda i: 100 + i * 90)
    high = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()
    assert high["risk_score"] > low + 30 and high["contributing_features"]


def test_analyze_unknown_service(client, models):
    assert client.post("/api/v1/predictions/analyze", json={"service_id": 99}).status_code == 404


def test_pipeline_stores_predictions_and_services_show_risk(client, models, monkeypatch):
    monkeypatch.setenv("MONITORED_TARGETS", "demo-workload|c1|http://wl:8080")
    get_settings.cache_clear()
    state.clear_all()
    from app.database.session import SessionLocal
    with SessionLocal() as db:
        bootstrap.register_targets(db)

    async def fetch(targets):
        return {"demo-workload": ("prometheus", WL)}

    async def probe(url):
        return True, 95.0

    saved = deps.fetch_metrics, deps.probe
    deps.fetch_metrics, deps.probe = fetch, probe
    try:
        for _ in range(7):
            asyncio.run(pipeline.tick())
    finally:
        deps.fetch_metrics, deps.probe = saved
        get_settings.cache_clear()
    latest = client.get("/api/v1/predictions/latest").json()
    assert len(latest) == 1 and latest[0]["service_name"] == "demo-workload" and latest[0]["risk_level"] == "LOW"
    sid = latest[0]["service_id"]
    hist = client.get(f"/api/v1/predictions/{sid}").json()
    assert len(hist) == 3                                     # first 4 ticks have < 5 samples
    s = client.get(f"/api/v1/services/{sid}").json()
    assert s["latest_risk_score"] is not None and s["anomaly_detected"] is False
    assert client.get("/api/v1/predictions/999").status_code == 404


def test_settings_defaults_validation_and_effect(client, svc):
    assert client.get("/api/v1/settings").json()["risk_critical"] == 80
    assert client.patch("/api/v1/settings", json={"risk_moderate": 70, "risk_high": 60}).status_code == 422
    assert client.patch("/api/v1/settings", json={"risk_critical": 50}).status_code == 422    # must stay above risk_high
    assert client.patch("/api/v1/settings", json={"nonsense": 1}).status_code == 422
    feed(client, 12, cpu_usage=lambda i: 30 + i * 4, memory_usage=lambda i: 36 + i * 3, response_time=lambda i: 100 + i * 70)
    before = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()
    r = client.patch("/api/v1/settings", json={"risk_moderate": 1, "risk_high": 2, "risk_critical": 3})
    assert r.status_code == 200 and r.json()["risk_critical"] == 3
    after = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()
    assert after["risk_score"] == before["risk_score"] and after["risk_level"] == "CRITICAL"   # same score, new cut-offs


def test_anomaly_threshold_is_configurable(client, svc):
    feed(client, 11)
    feed(client, 1, cpu_usage=60)
    r = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()
    client.patch("/api/v1/settings", json={"anomaly_threshold": 0.0})
    r0 = client.post("/api/v1/predictions/analyze", json={"service_id": svc["id"]}).json()
    assert r0["anomaly_detected"] is True            # threshold 0 flags everything
    assert isinstance(r["anomaly_detected"], bool)
