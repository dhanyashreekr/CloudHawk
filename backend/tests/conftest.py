import os
import tempfile

_db = os.path.join(tempfile.gettempdir(), "cloudhawk_test.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_db}"
os.environ["SEED_DEMO_DATA"] = "false"
_models = os.path.join(tempfile.gettempdir(), "cloudhawk_test_models")
os.environ["MODEL_DIR"] = _models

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


@pytest.fixture(scope="session")
def models():
    """Train small models once per test session (synthetic data, ~10 s)."""
    from app.ml import engine
    from app.ml.training import train_all
    train_all(_models, scale=0.2)
    engine._engine = None
    return _models


class FakeExecutor:
    """Stands in for the real executor: records calls, can fail, can 'heal' the fake infrastructure."""

    def __init__(self):
        self.calls, self.ok, self.detail, self.heals = [], True, "done", None

    async def run(self, action, target):
        self.calls.append((action, target.name))
        if self.ok and self.heals is not None:
            self.heals[target.url] = True
        return self.ok, self.detail


@pytest.fixture
def heal(client, monkeypatch):
    """Two allowlisted services + one NON-allowlisted service, fake executor and fake health probe."""
    from app.api.routes import healing as healing_routes
    from app.core.config import get_settings
    from app.database.session import SessionLocal
    from app.deps import deps
    from app.healing import engine
    from app.models import Service
    from app.monitoring import state
    from app.services import bootstrap

    monkeypatch.setenv("MONITORED_TARGETS", "demo-workload|cloudhawk-demo-workload|http://wl:8080,demo-api|cloudhawk-demo-api|http://api:8080")
    get_settings.cache_clear()
    state.clear_all()
    healing_routes._calls.clear()
    monkeypatch.setattr(engine, "SETTLE_SCALE", 0)
    monkeypatch.setattr(engine, "VERIFY_INTERVAL", 0.01)
    with SessionLocal() as db:
        bootstrap.register_targets(db)
        db.add(Service(service_name="postgres", container_id="cloudhawk-postgres"))
        db.commit()
    alive = {"http://wl:8080": True, "http://api:8080": True}
    ex = FakeExecutor()
    ex.heals = alive

    async def probe(url):
        return alive.get(url, False), 90.0 if alive.get(url) else None

    saved = deps.executor, deps.probe
    deps.executor, deps.probe = ex, probe
    ids = {s["service_name"]: s["id"] for s in client.get("/api/v1/services").json()}
    yield type("Heal", (), {"client": client, "ids": ids, "ex": ex, "alive": alive})
    deps.executor, deps.probe = saved
    get_settings.cache_clear()
