from datetime import datetime, timedelta, timezone

from app.database.session import SessionLocal
from app.models import Metric, Prediction, Service
from app.services import runtime_settings as rs


def add_metric(db, svc, age_s, cpu=30, mem=40, rt=100, net_in=10, net_out=5):
    db.add(Metric(service_id=svc.id, timestamp=datetime.now(timezone.utc) - timedelta(seconds=age_s), cpu_usage=cpu,
                  memory_usage=mem, network_in=net_in, network_out=net_out, disk_usage=30, response_time=rt, error_rate=0.2))


def add_pred(db, svc, score, level, age_s=5):
    db.add(Prediction(service_id=svc.id, timestamp=datetime.now(timezone.utc) - timedelta(seconds=age_s), risk_score=score,
                      risk_level=level, anomaly_detected=False, predicted_failure=False, model_version="t"))


def test_summary_counts_score_and_distribution(heal):
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        a, b, c = (db.get(Service, heal.ids[n]) for n in ("demo-workload", "demo-api", "postgres"))
        a.status, a.last_health_check = "healthy", now
        b.status, b.last_health_check = "critical", now
        c.status, c.last_health_check = "healthy", now - timedelta(minutes=10)          # stale -> unknown
        add_metric(db, a, 5)
        add_pred(db, a, 10, "LOW")
        add_pred(db, b, 90, "CRITICAL")
        db.commit()
    heal.client.post("/api/v1/incidents", json={"service_id": heal.ids["demo-api"], "severity": "HIGH", "description": "needs a look"})
    body = heal.client.get("/api/v1/overview/summary").json()
    s = body["summary"]
    assert (s["total_services"], s["healthy"], s["critical"], s["unknown"], s["warning"]) == (3, 1, 1, 1, 0)
    assert s["active_incidents"] == 1
    assert s["health_score"] == round((90 + 10 + 50) / 3)                                # 100-risk, 100-risk, unknown=50
    assert body["risk_distribution"] == {"LOW": 1, "MODERATE": 0, "HIGH": 0, "CRITICAL": 1, "UNSCORED": 1}
    by = {x["name"]: x for x in body["services"]}
    assert by["postgres"]["status"] == "unknown" and by["demo-workload"]["cpu"] == 30
    assert len(body["recent_incidents"]) == 1 and body["system"]["interval_seconds"] >= 2


def test_summary_series_groups_by_minute_and_sums_network(heal):
    with SessionLocal() as db:
        a, b = db.get(Service, heal.ids["demo-workload"]), db.get(Service, heal.ids["demo-api"])
        for svc, cpu in ((a, 20), (b, 40)):
            add_metric(db, svc, 3, cpu=cpu, net_in=10, net_out=2)
        add_metric(db, a, 45 * 60)                                                        # older than 30 minutes: excluded
        db.commit()
    series = heal.client.get("/api/v1/overview/summary").json()["series"]
    assert len(series) >= 1
    tot_cpu = [p["cpu"] for p in series]
    assert 30 in tot_cpu or any(abs(c - 30) < 0.01 for c in tot_cpu)                       # avg of 20 and 40
    assert any(p["net_in"] == 20 for p in series)                                         # per-service averages summed


def test_activity_feed_has_stable_ids_and_is_sorted(heal):
    c = heal.client
    c.post("/api/v1/incidents", json={"service_id": heal.ids["demo-workload"], "severity": "LOW", "description": "first"})
    iid = c.get("/api/v1/incidents").json()[0]["id"]
    c.patch(f"/api/v1/incidents/{iid}", json={"status": "RESOLVED"})
    items = c.get("/api/v1/overview/activity").json()
    assert [i["id"] for i in items] == [f"i{iid}r", f"i{iid}c"]
    assert items[0]["type"] == "incident_resolved" and items[1]["severity"] == "LOW"
    assert len(c.get("/api/v1/overview/activity?limit=1").json()) == 1


def test_history_downsampling(heal):
    sid = heal.ids["demo-workload"]
    with SessionLocal() as db:
        svc = db.get(Service, sid)
        for i in range(100):
            add_metric(db, svc, 100 - i, cpu=i)
        db.commit()
    full = heal.client.get(f"/api/v1/metrics/history?service_id={sid}&minutes=10").json()
    small = heal.client.get(f"/api/v1/metrics/history?service_id={sid}&minutes=10&max_points=20").json()
    assert len(full) == 100 and len(small) <= 20
    assert abs(sum(m["cpu_usage"] for m in small) / len(small) - 49.5) < 3                 # averages preserved
    assert heal.client.get(f"/api/v1/metrics/history?service_id={sid}&max_points=2").status_code == 422


def test_collection_interval_default_comes_from_env_and_can_be_changed(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setenv("COLLECTION_INTERVAL_SECONDS", "7")
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/settings").json()["collection_interval_seconds"] == 7
        assert client.patch("/api/v1/settings", json={"collection_interval_seconds": 1}).status_code == 422
        assert client.patch("/api/v1/settings", json={"collection_interval_seconds": 15}).json()["collection_interval_seconds"] == 15
    finally:
        get_settings.cache_clear()


def test_settings_validation_and_null_anomaly_threshold(client):
    c = client
    assert c.patch("/api/v1/settings", json={"recovery_cooldown_seconds": 1}).status_code == 422
    assert c.patch("/api/v1/settings", json={"max_recovery_attempts": 99}).status_code == 422
    assert c.patch("/api/v1/settings", json={"notify_min_severity": "LOUD"}).status_code == 422
    assert c.patch("/api/v1/settings", json={"auto_healing_enabled": True}).status_code == 422     # only via /healing/enable
    assert c.patch("/api/v1/settings", json={"kill_switch": True}).status_code == 422
    r = c.patch("/api/v1/settings", json={"anomaly_threshold": 0.7, "safe_mode": False, "notifications_enabled": False}).json()
    assert r["anomaly_threshold"] == 0.7 and r["safe_mode"] is False and r["notifications_enabled"] is False
    assert c.patch("/api/v1/settings", json={"anomaly_threshold": None}).json()["anomaly_threshold"] is None   # back to the trained default
    assert c.get("/api/v1/settings").json()["safe_mode"] is False                                              # persisted
