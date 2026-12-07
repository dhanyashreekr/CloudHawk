"""End to end through the real pipeline: outage -> incident -> (disabled: nothing) -> enabled recovery -> verified -> resolved."""
import asyncio

from app.deps import deps
from app.monitoring import pipeline

WL = {"cpu_usage_percent": 28.0, "memory_usage_percent": 35.0, "network_in_kbps": 1.0, "network_out_kbps": 1.0,
      "disk_usage_percent": 30.0, "response_time_ms": 90.0, "error_rate_percent": 0.3}


def test_outage_to_verified_recovery(heal, models):
    c, alive = heal.client, heal.alive

    async def fetch(targets):
        return {t.name: ("prometheus", WL) for t in targets if alive[t.url]}

    async def probe(url):
        return alive[url], (90.0 if alive[url] else None)

    deps.fetch_metrics, deps.probe = fetch, probe

    def actions():
        return c.get("/api/v1/healing/actions").json()

    def by_type(t):
        return next(i for i in incidents() if i["incident_type"] == t)

    def incidents(status=None):
        return c.get("/api/v1/incidents" + (f"?status={status}" if status else "")).json()

    async def scenario():
        for _ in range(7):                                    # healthy baseline: predictions start
            await pipeline.tick()
        alive["http://wl:8080"] = False                       # outage
        for _ in range(4):
            await pipeline.tick()
        assert [i["incident_type"] for i in incidents("open")] == ["SERVICE_UNAVAILABLE"]
        assert actions() == []                                # auto-healing is OFF by default: nothing happens

        c.post("/api/v1/healing/enable", json={"confirm": True})
        await pipeline.tick()
        assert [a["action_status"] for a in actions()] == ["REJECTED"]          # safe mode: restart needs approval
        assert {i["incident_type"] for i in incidents("open") + incidents("investigating")} >= {"SERVICE_UNAVAILABLE"}
        assert by_type("SERVICE_UNAVAILABLE")["status"] == "INVESTIGATING" and heal.ex.calls == []

        c.patch("/api/v1/settings", json={"safe_mode": False})
        await pipeline.tick()                                 # plans the restart and launches it
        await asyncio.sleep(0.3)
        done = [a for a in actions() if a["action_status"] == "SUCCESS"]
        assert len(done) == 1 and done[0]["action_type"] == "restart_process" and done[0]["execution_mode"] == "AUTOMATIC"
        assert heal.ex.calls == [("restart_process", "demo-workload")]          # exactly one action, even if a risk incident also opened

        for _ in range(12):                                   # fresh window -> predictions -> verified recovery
            await pipeline.tick()
        assert all(i["status"] == "RESOLVED" for i in incidents())
        inc = by_type("SERVICE_UNAVAILABLE")
        assert "restart_process" in inc["resolution"] and inc["resolved_at"]
        n = len(actions())
        for _ in range(3):
            await pipeline.tick()
        assert len(actions()) == n                            # no recovery loop after resolution

    asyncio.run(scenario())
    assert c.get(f"/api/v1/services/{heal.ids['demo-workload']}").json()["status"] == "healthy"
    assert c.get(f"/api/v1/services/{heal.ids['demo-api']}").json()["status"] == "healthy"     # neighbour untouched
    assert all(call[1] == "demo-workload" for call in heal.ex.calls)


def test_demo_reset_clears_faults_and_closes_incidents(heal):
    from app.api.routes import simulation
    simulation._calls.clear()
    calls = []

    async def admin(target, path, body=None, method="POST"):
        calls.append((target.name, path))
        return {}

    deps.admin_call = admin
    heal.client.post("/api/v1/incidents", json={"service_id": heal.ids["demo-workload"], "severity": "LOW", "description": "stale"})
    r = heal.client.post("/api/v1/simulation/reset").json()
    assert r["incidents_closed"] == 1 and sorted(calls) == [("demo-api", "/admin/recover"), ("demo-workload", "/admin/recover")]
    assert heal.client.get("/api/v1/incidents?status=open").json() == []
