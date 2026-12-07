import asyncio

import pytest

from app.database.session import SessionLocal
from app.healing import engine
from app.models import HealingAction, Incident
from app.services import incidents as inc_rules
from app.services import runtime_settings as rs


def set_(**kw):
    with SessionLocal() as db:
        rs.save(db, kw)


def trigger(h, service="demo-workload", action="restart_process", confirm=True):
    return h.client.post("/api/v1/healing/actions/trigger",
                         json={"service_id": h.ids[service], "action_type": action, "confirm": confirm})


def open_incident(h, service="demo-workload", itype="SERVICE_UNAVAILABLE", severity="CRITICAL"):
    with SessionLocal() as db:
        from app.models import Service
        svc = db.get(Service, h.ids[service])
        inc_rules.open_incident(db, svc, itype, severity, "test incident", rs.load(db))
        return db.query(Incident).filter_by(service_id=svc.id, incident_type=itype).one().id


def plan(settings=None):
    with SessionLocal() as db:
        return engine.plan_auto_actions(db, settings or rs.load(db))


# ---------------------------------------------------------------- safe defaults and switches
def test_safe_defaults(heal):
    s = heal.client.get("/api/v1/healing/status").json()
    assert s["auto_healing_enabled"] is False and s["safe_mode"] is True and s["kill_switch"] is False
    assert s["mode"] == "manual approval" and s["allowed_services"] == ["demo-workload", "demo-api"]
    assert {a["action"] for a in s["allowed_actions"]} == {"reduce_load", "restore_normal", "restart_process", "restart_container"}


def test_enable_requires_confirmation_and_disable_is_immediate(heal):
    c = heal.client
    assert c.post("/api/v1/healing/enable", json={}).status_code == 400
    assert c.post("/api/v1/healing/enable", json={"confirm": True}).json()["auto_healing_enabled"] is True
    assert c.post("/api/v1/healing/disable").json()["auto_healing_enabled"] is False


def test_kill_switch_blocks_everything_and_disables_auto(heal):
    c = heal.client
    c.post("/api/v1/healing/enable", json={"confirm": True})
    s = c.post("/api/v1/healing/kill-switch", json={"engaged": True}).json()
    assert s["kill_switch"] is True and s["auto_healing_enabled"] is False and "kill switch" in s["mode"]
    assert trigger(heal).status_code == 423
    assert c.post("/api/v1/healing/enable", json={"confirm": True}).status_code == 423
    open_incident(heal)
    assert plan()[0] == []
    assert c.post("/api/v1/healing/kill-switch", json={"engaged": False}).json()["kill_switch"] is False
    assert heal.ex.calls == []


def test_kill_switch_cancels_an_action_that_has_not_started(heal):
    with SessionLocal() as db:
        from app.models import Service
        svc = db.get(Service, heal.ids["demo-workload"])
        row = engine.create(db, svc, "restart_process", "test", "MANUAL")
        rid = row.id
    set_(kill_switch=True)
    asyncio.run(engine.run_action(rid))
    with SessionLocal() as db:
        a = db.get(HealingAction, rid)
        assert a.action_status == "FAILED" and "kill switch" in a.result.lower()
    assert heal.ex.calls == []


def test_sensitive_endpoints_are_rate_limited(heal):
    codes = [heal.client.post("/api/v1/healing/disable").status_code for _ in range(22)]
    assert codes.count(200) == 20 and codes[-1] == 429


# ---------------------------------------------------------------- manual recovery validation
def test_manual_action_needs_confirmation(heal):
    assert trigger(heal, confirm=False).status_code == 400
    assert heal.ex.calls == []


def test_only_allowlisted_services_and_actions(heal):
    assert trigger(heal, service="postgres").status_code == 403           # not an allowlisted demo service
    assert trigger(heal, action="rm -rf /").status_code == 400            # not an allowlisted action
    assert trigger(heal, action="stop_container").status_code == 400
    assert heal.client.post("/api/v1/healing/actions/trigger", json={"service_id": 999, "action_type": "restart_process", "confirm": True}).status_code == 404
    assert heal.ex.calls == []
    with SessionLocal() as db:
        assert db.query(HealingAction).count() == 0


def test_successful_recovery_is_verified_and_logged(heal):
    inc_id = open_incident(heal)
    heal.alive["http://wl:8080"] = False
    r = trigger(heal)
    assert r.status_code == 202
    a = heal.client.get(f"/api/v1/healing/actions/{r.json()['id']}").json()
    assert a["action_status"] == "SUCCESS" and "verified" in a["result"].lower() and a["execution_mode"] == "MANUAL"
    assert a["incident_id"] == inc_id and a["completed_at"] and a["duration_seconds"] is not None
    assert heal.ex.calls == [("restart_process", "demo-workload")]
    assert heal.client.get(f"/api/v1/services/{heal.ids['demo-workload']}").json()["status"] == "healthy"
    detail = heal.client.get(f"/api/v1/incidents/{inc_id}").json()
    assert [x["id"] for x in detail["healing_actions"]] == [a["id"]]


def test_executor_failure_is_recorded_as_failed(heal):
    heal.ex.ok, heal.ex.detail = False, "boom"
    a = heal.client.get(f"/api/v1/healing/actions/{trigger(heal).json()['id']}").json()
    assert a["action_status"] == "FAILED" and a["result"] == "boom"


def test_action_that_does_not_fix_the_service_is_failed(heal):
    set_(action_timeout_seconds=1)
    heal.ex.heals = None                       # executor "works" but the service stays down
    heal.alive["http://wl:8080"] = False
    a = heal.client.get(f"/api/v1/healing/actions/{trigger(heal).json()['id']}").json()
    assert a["action_status"] == "FAILED" and "did not pass health checks" in a["result"]


def test_executor_timeout_is_handled(heal):
    set_(action_timeout_seconds=1)

    async def slow(action, target):
        await asyncio.sleep(5)
        return True, "late"

    heal.ex.run = slow
    a = heal.client.get(f"/api/v1/healing/actions/{trigger(heal).json()['id']}").json()
    assert a["action_status"] == "FAILED" and "timed out" in a["result"]


def test_cooldown_and_max_attempts(heal):
    assert trigger(heal, action="reduce_load").status_code == 202
    r = trigger(heal, action="reduce_load")
    assert r.status_code == 429 and "cooldown" in r.json()["detail"].lower()
    assert trigger(heal, service="demo-api", action="reduce_load").status_code == 202     # cooldown is per service
    set_(recovery_cooldown_seconds=0, max_recovery_attempts=2)
    assert trigger(heal, action="reduce_load").status_code == 202                          # attempt 2 for demo-workload
    r = trigger(heal, action="reduce_load")
    assert r.status_code == 429 and "maximum" in r.json()["detail"].lower()


def test_only_one_action_in_flight_per_service(heal):
    with SessionLocal() as db:
        from app.models import Service
        engine.create(db, db.get(Service, heal.ids["demo-workload"]), "restart_process", "x", "MANUAL")
    r = trigger(heal, action="reduce_load")
    assert r.status_code == 409


def test_actions_list_filters(heal):
    set_(recovery_cooldown_seconds=0)
    trigger(heal, action="reduce_load")
    trigger(heal, service="demo-api", action="restore_normal")
    c = heal.client
    assert len(c.get("/api/v1/healing/actions").json()) == 2
    assert len(c.get(f"/api/v1/healing/actions?service_id={heal.ids['demo-api']}").json()) == 1
    assert len(c.get("/api/v1/healing/actions?status=failed").json()) == 0
    assert c.get("/api/v1/healing/actions/999").status_code == 404


# ---------------------------------------------------------------- automatic recovery policy
def test_auto_healing_is_off_by_default(heal):
    open_incident(heal)
    ids, _ = plan()
    assert ids == []
    with SessionLocal() as db:
        assert db.query(HealingAction).count() == 0


def test_safe_mode_blocks_disruptive_automatic_actions_once(heal):
    inc = open_incident(heal)
    set_(auto_healing_enabled=True)             # safe_mode stays True
    assert plan()[0] == [] and plan()[0] == []
    with SessionLocal() as db:
        rows = db.query(HealingAction).all()
        assert len(rows) == 1 and rows[0].action_status == "REJECTED" and rows[0].execution_mode == "AUTOMATIC"
        assert "safe mode" in rows[0].result.lower()
        assert db.get(Incident, inc).status == "INVESTIGATING"
    assert heal.ex.calls == []


def test_automatic_restart_when_safe_mode_is_off(heal):
    inc = open_incident(heal)
    set_(auto_healing_enabled=True, safe_mode=False)
    ids, _ = plan()
    assert len(ids) == 1
    asyncio.run(engine.run_action(ids[0]))
    with SessionLocal() as db:
        a = db.get(HealingAction, ids[0])
        assert (a.action_type, a.execution_mode, a.incident_id, a.action_status) == ("restart_process", "AUTOMATIC", inc, "SUCCESS")


def test_degraded_service_escalates_from_gentle_to_disruptive(heal):
    open_incident(heal, itype="HIGH_FAILURE_RISK", severity="HIGH")
    set_(auto_healing_enabled=True, recovery_cooldown_seconds=0, max_recovery_attempts=10)
    taken = []
    for _ in range(3):
        ids, _ = plan()
        if not ids:
            break
        asyncio.run(engine.run_action(ids[0]))
        with SessionLocal() as db:
            taken.append(db.get(HealingAction, ids[0]).action_type)
    assert taken == ["reduce_load", "restore_normal"]            # third step (restart) is disruptive -> safe mode blocks it
    with SessionLocal() as db:
        assert db.query(HealingAction).filter_by(action_status="REJECTED", action_type="restart_process").count() == 1


def test_automatic_attempts_are_capped(heal):
    open_incident(heal, itype="HIGH_FAILURE_RISK", severity="HIGH")
    set_(auto_healing_enabled=True, recovery_cooldown_seconds=0, max_recovery_attempts=1)
    ids, _ = plan()
    asyncio.run(engine.run_action(ids[0]))
    assert plan()[0] == [] and plan()[0] == []
    with SessionLocal() as db:
        rejected = db.query(HealingAction).filter_by(action_status="REJECTED").all()
        assert len(rejected) == 1 and "maximum" in rejected[0].result.lower()


def test_low_severity_and_foreign_services_are_never_healed(heal):
    open_incident(heal, itype="HIGH_LATENCY", severity="MEDIUM")
    open_incident(heal, service="postgres", itype="SERVICE_UNAVAILABLE", severity="CRITICAL")
    set_(auto_healing_enabled=True, safe_mode=False)
    assert plan()[0] == []
    assert heal.ex.calls == []


def test_recovery_loop_is_prevented_by_cooldown(heal):
    open_incident(heal, itype="HIGH_FAILURE_RISK", severity="HIGH")
    set_(auto_healing_enabled=True)                       # default cooldown 60 s
    ids, _ = plan()
    asyncio.run(engine.run_action(ids[0]))
    assert plan()[0] == []                                # still inside the cooldown
