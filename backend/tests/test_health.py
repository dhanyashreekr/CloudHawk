def test_liveness(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["service"] == "CloudHawk"


def test_readiness_checks_database(client):
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_overview_summary_empty_state(client):
    body = client.get("/api/v1/overview/summary").json()
    assert body["summary"]["total_services"] == 0 and body["summary"]["health_score"] is None
    assert body["series"] == [] and body["recent_incidents"] == []
    assert client.get("/api/v1/overview/activity").json() == []
    assert client.get("/api/v1/overview/demo").status_code == 404          # generated demo data is gone
