import os
import sys

os.environ.update({"AGENT_TOKEN": "secret", "ALLOWED_TARGETS": "cloudhawk-demo-workload,cloudhawk-demo-api"})
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient  # noqa: E402

import agent  # noqa: E402

H = {"Authorization": "Bearer secret"}


class FakeContainer:
    def __init__(self, labels):
        self.labels, self.restarted = labels, False

    def restart(self, timeout=10):
        self.restarted = True


class FakeClient:
    def __init__(self, containers):
        self.containers = self
        self._c = containers

    def get(self, name):
        if name not in self._c:
            raise agent.docker.errors.NotFound("nope")
        return self._c[name]


def setup(monkeypatch, containers):
    monkeypatch.setattr(agent, "get_client", lambda: FakeClient(containers))
    return TestClient(agent.app)


def test_requires_token(monkeypatch):
    c = setup(monkeypatch, {})
    body = {"action": "restart_container", "target": "cloudhawk-demo-workload"}
    assert c.post("/v1/actions", json=body).status_code == 401
    assert c.post("/v1/actions", json=body, headers={"Authorization": "Bearer nope"}).status_code == 401


def test_restarts_allowlisted_managed_container(monkeypatch):
    box = FakeContainer({"cloudhawk.managed": "true"})
    c = setup(monkeypatch, {"cloudhawk-demo-workload": box})
    r = c.post("/v1/actions", json={"action": "restart_container", "target": "cloudhawk-demo-workload"}, headers=H)
    assert r.status_code == 200 and box.restarted


def test_rejects_other_actions_and_targets(monkeypatch):
    other = FakeContainer({"cloudhawk.managed": "true"})
    c = setup(monkeypatch, {"postgres": other, "cloudhawk-demo-workload": other})
    for body in ({"action": "stop_container", "target": "cloudhawk-demo-workload"},
                 {"action": "exec", "target": "cloudhawk-demo-workload"},
                 {"action": "restart_container", "target": "postgres"}):
        assert c.post("/v1/actions", json=body, headers=H).status_code == 403
    assert not other.restarted


def test_rejects_unlabelled_container(monkeypatch):
    box = FakeContainer({})
    c = setup(monkeypatch, {"cloudhawk-demo-workload": box})
    r = c.post("/v1/actions", json={"action": "restart_container", "target": "cloudhawk-demo-workload"}, headers=H)
    assert r.status_code == 403 and not box.restarted


def test_no_token_configured_refuses_everything(monkeypatch):
    monkeypatch.delenv("AGENT_TOKEN")
    c = setup(monkeypatch, {})
    assert c.post("/v1/actions", json={"action": "restart_container", "target": "x"}, headers={"Authorization": "Bearer "}).status_code == 401
