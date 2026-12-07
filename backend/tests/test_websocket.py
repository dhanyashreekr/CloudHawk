"""Milestone 7: WebSocket live updates."""
import asyncio

import pytest
from starlette.websockets import WebSocketDisconnect

from app.websocket.manager import manager
from tests.test_monitoring import WL, fake, registered, _reset  # noqa: F401  (reuse the fake infrastructure)

WS = "/api/v1/ws"


def test_connect_sends_hello_and_replies_to_ping(client):
    with client.websocket_connect(WS) as ws:
        hello = ws.receive_json()
        assert hello["type"] == "hello" and hello["data"]["heartbeat_seconds"] > 0
        ws.send_text("ping")
        assert ws.receive_json()["type"] == "pong"
    assert manager.count == 0                        # the session is cleaned up on disconnect


def test_published_event_reaches_client_with_increasing_seq(client):
    with client.websocket_connect(WS) as ws:
        ws.receive_json()                            # hello
        manager.publish("healing_status", {"mode": "x"})
        manager.publish("healing_status", {"mode": "y"})
        a, b = ws.receive_json(), ws.receive_json()
        assert (a["type"], a["data"]["mode"]) == ("healing_status", "x")
        assert b["data"]["mode"] == "y" and b["seq"] > a["seq"] and "ts" in a


def test_event_goes_to_every_client(client):
    with client.websocket_connect(WS) as one, client.websocket_connect(WS) as two:
        one.receive_json(), two.receive_json()
        manager.publish("tick", {"ticks": 1})
        assert one.receive_json()["type"] == "tick" and two.receive_json()["type"] == "tick"


def test_publish_with_nobody_connected_is_a_no_op():
    manager.publish("tick", {"ticks": 1})           # must not raise


def test_foreign_origin_is_refused(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(WS, headers={"origin": "http://evil.example"}):
            pass
    assert manager.count == 0


def test_allowed_origin_is_accepted(client):
    with client.websocket_connect(WS, headers={"origin": "http://localhost:3000"}) as ws:
        assert ws.receive_json()["type"] == "hello"


def test_connection_cap(client, monkeypatch):
    monkeypatch.setattr("app.websocket.manager.MAX_CONNECTIONS", 1)
    with client.websocket_connect(WS) as first:
        first.receive_json()
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(WS):
                pass


def test_kill_switch_publishes_healing_status(client):
    with client.websocket_connect(WS) as ws:
        ws.receive_json()
        assert client.post("/api/v1/healing/kill-switch", json={"engaged": True}).status_code == 200
        msg = ws.receive_json()
        assert msg["type"] == "healing_status" and msg["data"]["kill_switch"] is True


def test_settings_change_publishes_event(client):
    with client.websocket_connect(WS) as ws:
        ws.receive_json()
        assert client.patch("/api/v1/settings", json={"safe_mode": False}).status_code == 200
        msg = ws.receive_json()
        assert msg["type"] == "settings_updated" and msg["data"]["changed"] == ["safe_mode"]


def test_rejected_settings_change_publishes_nothing(client, monkeypatch):
    events = []
    monkeypatch.setattr(manager, "publish", lambda t, d=None: events.append(t))
    assert client.patch("/api/v1/settings", json={"risk_moderate": 90, "risk_high": 50}).status_code == 422
    assert events == []


def test_tick_publishes_one_event_with_every_service(registered, client, monkeypatch):
    from app.monitoring import pipeline
    events = []
    monkeypatch.setattr(manager, "publish", lambda t, d=None: events.append((t, d)))
    fake({"demo-workload": WL, "demo-api": WL}, {"http://wl:8080": (True, 90.0), "http://api:8080": (True, 95.0)})
    asyncio.run(pipeline.tick())
    ticks = [d for t, d in events if t == "tick"]
    assert len(ticks) == 1
    by_name = {s["service"]: s for s in ticks[0]["services"]}
    assert set(by_name) == {"demo-workload", "demo-api"}
    assert by_name["demo-workload"]["cpu"] == 30.0 and by_name["demo-workload"]["response_ms"] == 90.0
    assert by_name["demo-workload"]["status"] == "healthy" and by_name["demo-workload"]["reachable"] is True
    assert ticks[0]["ticks"] >= 1


def test_tick_publishes_incident_created_when_a_service_stays_down(registered, client, monkeypatch):
    from app.monitoring import pipeline
    events = []
    monkeypatch.setattr(manager, "publish", lambda t, d=None: events.append((t, d)))
    fake({"demo-workload": WL, "demo-api": WL}, {"http://api:8080": (True, 95.0)})     # workload never answers
    for _ in range(3):
        asyncio.run(pipeline.tick())
    created = [d for t, d in events if t == "incident_created"]
    assert created and created[0]["service"] == "demo-workload" and created[0]["incident_type"] == "SERVICE_UNAVAILABLE"
