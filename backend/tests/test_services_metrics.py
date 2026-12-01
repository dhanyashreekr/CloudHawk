from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models import Service
from app.services.seed import seed_demo_data


def ingest(client, **kw):
    body = {"service_name": "demo-workload", "cpu_usage": 30, "memory_usage": 40, "response_time": 100}
    body.update(kw)
    return client.post("/api/v1/metrics/ingest", json=body)


def test_register_and_list(client, svc):
    assert svc["status"] == "unknown"
    r = client.get("/api/v1/services")
    assert [s["service_name"] for s in r.json()] == ["demo-workload"]
    assert client.get(f"/api/v1/services/{svc['id']}").status_code == 200


def test_duplicate_and_invalid_names_rejected(client, svc):
    assert client.post("/api/v1/services", json={"service_name": "demo-workload"}).status_code == 409
    assert client.post("/api/v1/services", json={"service_name": "bad name!"}).status_code == 422


def test_unknown_service_404(client):
    assert client.get("/api/v1/services/999").status_code == 404
    assert ingest(client, service_name="nope").status_code == 404


def test_ingest_stores_metric_and_updates_status(client, svc):
    r = ingest(client)
    assert r.status_code == 201 and r.json()["service_status"] == "healthy"
    assert ingest(client, cpu_usage=80).json()["service_status"] == "warning"
    assert ingest(client, cpu_usage=95).json()["service_status"] == "critical"
    rows = client.get(f"/api/v1/services/{svc['id']}/metrics").json()
    assert len(rows) == 3 and rows[-1]["cpu_usage"] == 95
    assert client.get(f"/api/v1/services/{svc['id']}").json()["latest_metric"]["cpu_usage"] == 95


def test_ingest_validation(client, svc):
    assert ingest(client, cpu_usage=150).status_code == 422
    assert ingest(client, memory_usage=-1).status_code == 422
    assert ingest(client, network_in=-5).status_code == 422


def test_health_endpoint_and_staleness(client, svc):
    assert client.get(f"/api/v1/services/{svc['id']}/health").json()["is_stale"] is True
    ingest(client)
    h = client.get(f"/api/v1/services/{svc['id']}/health").json()
    assert h["is_stale"] is False and h["status"] == "healthy"
    old = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    ingest(client, timestamp=old)
    assert client.get(f"/api/v1/services/{svc['id']}/health").json()["status"] == "unknown"


def test_history_latest_and_filters(client, svc):
    for i in range(3):
        ingest(client, timestamp=(datetime.now(timezone.utc) - timedelta(minutes=i)).isoformat())
    ingest(client, timestamp=(datetime.now(timezone.utc) - timedelta(hours=3)).isoformat())
    assert len(client.get(f"/api/v1/metrics/history?service_id={svc['id']}&minutes=30").json()) == 3
    assert len(client.get("/api/v1/metrics/latest").json()) == 1
    assert len(client.get(f"/api/v1/metrics?service_id={svc['id']}&limit=2").json()) == 2
    assert client.get("/api/v1/metrics/history?service_id=999").status_code == 404


def test_seed_is_idempotent_and_labelled(client):
    with SessionLocal() as db:
        seed_demo_data(db)
        seed_demo_data(db)
        services = db.scalars(select(Service)).all()
    assert len(services) == 4
    assert all(s.meta["seeded"] is True for s in services)
    assert all(s.last_health_check is not None and s.last_health_check.tzinfo for s in services)
