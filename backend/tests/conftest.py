import os
import tempfile

_db = os.path.join(tempfile.gettempdir(), "cloudhawk_test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"
os.environ["SEED_DEMO_DATA"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.models  # noqa: E402,F401
from app.database.session import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def svc(client):
    r = client.post("/api/v1/services", json={"service_name": "demo-workload", "container_id": "c1"})
    assert r.status_code == 201
    return r.json()
