import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def test_liveness():
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok" and body["service"] == "CloudHawk"


def test_readiness_checks_database():
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    assert r.json()["database"] == "ok"


def test_demo_overview_is_labelled_as_demo():
    r = client.get("/api/v1/overview/demo")
    body = r.json()
    assert body["data_source"] == "initial-demo"
    assert len(body["series"]) == 30
    s = body["summary"]
    assert s["healthy"] + s["warning"] + s["critical"] == s["total_services"]
