from datetime import datetime, timedelta, timezone

from app.database.session import SessionLocal
from app.models import Incident, Prediction, Service
from app.monitoring import state
from app.services import incidents as rules
from app.services import runtime_settings as rs


def cfg():
    with SessionLocal() as db:
        return rs.load(db)


def add_predictions(db, svc, scores, anomaly=False):
    now = datetime.now(timezone.utc)
    for i, sc in enumerate(scores):
        db.add(Prediction(service_id=svc.id, timestamp=now + timedelta(milliseconds=i), risk_score=sc,
                          risk_level="LOW", anomaly_detected=anomaly, predicted_failure=False, model_version="t"))
    db.commit()


def test_duplicate_incidents_are_prevented(heal):
    with SessionLocal() as db:
        svc = db.get(Service, heal.ids["demo-workload"])
        assert rules.open_incident(db, svc, "SERVICE_UNAVAILABLE", "CRITICAL", "x", cfg()) is not None
        assert rules.open_incident(db, svc, "SERVICE_UNAVAILABLE", "CRITICAL", "again", cfg()) is None
        assert rules.open_incident(db, svc, "HIGH_LATENCY", "MEDIUM", "other type", cfg()) is not None
        assert db.query(Incident).count() == 2


def test_unavailable_rule_needs_the_observation_window(heal):
    st = state.get("demo-workload")
    with SessionLocal() as db:
        svc = db.get(Service, heal.ids["demo-workload"])
        st.consecutive_failures = 2                       # observation_window is 3
        assert rules.evaluate(db, svc, st, cfg()) == []
        st.consecutive_failures = 3
        ev = rules.evaluate(db, svc, st, cfg())
        assert [e["type"] for e in ev] == ["incident_created"] and ev[0]["data"]["incident_type"] == "SERVICE_UNAVAILABLE"
        assert rules.evaluate(db, svc, st, cfg()) == []   # no duplicate on the next tick


def test_single_noisy_prediction_does_not_create_an_incident(heal):
    st = state.get("demo-workload")
    with SessionLocal() as db:
        svc = db.get(Service, heal.ids["demo-workload"])
        add_predictions(db, svc, [10, 95, 10])
        assert rules.evaluate(db, svc, st, cfg()) == []
        add_predictions(db, svc, [92, 94, 96])
        ev = rules.evaluate(db, svc, st, cfg())
        assert ev and ev[0]["data"]["incident_type"] == "HIGH_FAILURE_RISK" and ev[0]["data"]["severity"] == "CRITICAL"


def test_incident_resolves_only_after_verified_recovery(heal):
    st = state.get("demo-workload")
    with SessionLocal() as db:
        svc = db.get(Service, heal.ids["demo-workload"])
        rules.open_incident(db, svc, "SERVICE_UNAVAILABLE", "CRITICAL", "down", cfg())
        svc.status = "healthy"
        db.commit()
        st.healthy_ticks = 1
        add_predictions(db, svc, [5, 5, 5])
        assert rules.maybe_resolve(db, svc, st, cfg()) == []          # not enough healthy checks yet
        st.healthy_ticks = 3
        add_predictions(db, svc, [5, 90, 5])
        assert rules.maybe_resolve(db, svc, st, cfg()) == []          # risk still high in the window
        add_predictions(db, svc, [4, 4, 4])
        svc.status = "critical"
        db.commit()
        assert rules.maybe_resolve(db, svc, st, cfg()) == []          # service still critical
        svc.status = "healthy"
        db.commit()
        ev = rules.maybe_resolve(db, svc, st, cfg())
        assert ev and ev[0]["type"] == "incident_resolved"
        inc = db.query(Incident).one()
        assert inc.status == "RESOLVED" and inc.resolved_at and "verified" in inc.resolution.lower()


def test_incident_api_create_filter_search_and_patch(client, heal):
    c, sid = heal.client, heal.ids["demo-workload"]
    r = c.post("/api/v1/incidents", json={"service_id": sid, "severity": "HIGH", "description": "disk filling up fast"})
    assert r.status_code == 201 and r.json()["status"] == "OPEN" and r.json()["service_name"] == "demo-workload"
    iid = r.json()["id"]
    assert c.post("/api/v1/incidents", json={"service_id": sid, "severity": "LOW", "description": "same type again"}).status_code == 409
    assert c.post("/api/v1/incidents", json={"service_id": 999, "severity": "LOW", "description": "nope"}).status_code == 404
    assert c.post("/api/v1/incidents", json={"service_id": sid, "severity": "SEVERE", "description": "bad"}).status_code == 422
    c.post("/api/v1/incidents", json={"service_id": heal.ids["demo-api"], "incident_type": "OTHER", "severity": "LOW", "description": "minor thing"})
    assert len(c.get("/api/v1/incidents").json()) == 2
    assert [i["id"] for i in c.get("/api/v1/incidents?severity=high").json()] == [iid]
    assert [i["id"] for i in c.get("/api/v1/incidents?q=disk").json()] == [iid]
    assert len(c.get("/api/v1/incidents?q=demo-api").json()) == 1
    assert len(c.get(f"/api/v1/incidents?service_id={sid}&status=open").json()) == 1
    p = c.patch(f"/api/v1/incidents/{iid}", json={"status": "RESOLVED", "resolution": "cleaned up"}).json()
    assert p["status"] == "RESOLVED" and p["resolved_at"] and p["resolution"] == "cleaned up"
    assert c.patch(f"/api/v1/incidents/{iid}", json={"status": "OPEN"}).json()["resolved_at"] is None
    assert c.patch(f"/api/v1/incidents/{iid}", json={"status": "DONE"}).status_code == 422
    assert c.patch("/api/v1/incidents/999", json={"status": "OPEN"}).status_code == 404
    assert c.get("/api/v1/incidents/999").status_code == 404


def test_anomaly_and_latency_incidents_do_not_resolve_while_their_condition_persists(heal):
    from app.models import Metric
    st = state.get("demo-workload")
    st.healthy_ticks = 5
    with SessionLocal() as db:
        svc = db.get(Service, heal.ids["demo-workload"])
        svc.status = "healthy"
        rules.open_incident(db, svc, "SUSTAINED_ANOMALY", "LOW", "a", cfg())
        rules.open_incident(db, svc, "HIGH_LATENCY", "MEDIUM", "l", cfg())
        now = datetime.now(timezone.utc)
        for i in range(3):
            db.add(Metric(service_id=svc.id, timestamp=now + timedelta(milliseconds=i), cpu_usage=30, memory_usage=40,
                          response_time=900, error_rate=0))
        db.commit()
        add_predictions(db, svc, [5, 5, 5], anomaly=True)
        assert rules.maybe_resolve(db, svc, st, cfg()) == []                 # anomalies + slow responses persist
        add_predictions(db, svc, [5, 5, 5], anomaly=False)
        ev = rules.maybe_resolve(db, svc, st, cfg())
        assert [e["data"]["incident_type"] for e in ev] == ["SUSTAINED_ANOMALY"]   # latency still high
        for i in range(3):
            db.add(Metric(service_id=svc.id, timestamp=now + timedelta(seconds=1, milliseconds=i), cpu_usage=30,
                          memory_usage=40, response_time=90, error_rate=0))
        db.commit()
        assert [e["data"]["incident_type"] for e in rules.maybe_resolve(db, svc, st, cfg())] == ["HIGH_LATENCY"]
