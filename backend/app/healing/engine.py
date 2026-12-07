"""Self-healing decision + execution engine.

Safety rules enforced here (see docs/security.md):
  * only services in the target allowlist, only actions in ACTIONS
  * kill switch blocks everything; auto-healing is OFF by default
  * safe mode: automatic mode may only run NON-disruptive actions
  * cooldown between actions, max attempts per service per 30 min, one action at a time per service
  * every attempt (including refusals) is stored as a HealingAction row and logged
  * success = the service passes health checks again after the action
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.targets import Target, target_for
from app.database.session import SessionLocal
from app.deps import deps
from app.healing.executor import ACTIONS
from app.models import HealingAction, Incident, Service
from app.monitoring import state
from app.services import runtime_settings
from app.websocket.manager import manager

log = logging.getLogger("cloudhawk.audit")
SETTLE_SECONDS = {"restart_process": 3.0, "restart_container": 4.0}
SETTLE_SCALE = 1.0          # tests set this to 0
VERIFY_INTERVAL = 2.0
ATTEMPT_WINDOW = timedelta(minutes=30)
LADDERS = {
    "unavailable": ["restart_process", "restart_container"],
    "degraded": ["reduce_load", "restore_normal", "restart_process", "restart_container"],
}
_tasks: set[asyncio.Task] = set()


class HealingError(Exception):
    def __init__(self, message: str, status: int = 409, code: str = "blocked") -> None:
        super().__init__(message)
        self.status, self.code = status, code


def _now() -> datetime:
    return datetime.now(timezone.utc)


def validate(db: Session, service: Service, action: str, settings: dict) -> Target:
    if settings["kill_switch"]:
        raise HealingError("Kill switch is engaged. No recovery actions can run.", 423, "kill_switch")
    target = target_for(service.service_name)
    if target is None:
        raise HealingError(f"'{service.service_name}' is not an allowlisted demo service.", 403, "not_allowlisted")
    if action not in ACTIONS:
        raise HealingError(f"Unknown action '{action}'.", 400, "unknown_action")
    if db.scalars(select(HealingAction).where(HealingAction.service_id == service.id,
                                              HealingAction.action_status.in_(["PENDING", "RUNNING"]))).first():
        raise HealingError("Another recovery action is already running for this service.", 409, "in_flight")
    last = db.scalars(select(HealingAction).where(HealingAction.service_id == service.id,
                                                  HealingAction.action_status != "REJECTED")
                      .order_by(HealingAction.started_at.desc()).limit(1)).first()
    if last:
        wait = settings["recovery_cooldown_seconds"] - (_now() - last.started_at).total_seconds()
        if wait > 0:
            raise HealingError(f"Cooldown active: wait {int(wait) + 1}s before the next action.", 429, "cooldown")
    n = db.scalar(select(func.count(HealingAction.id)).where(
        HealingAction.service_id == service.id, HealingAction.action_status != "REJECTED",
        HealingAction.started_at >= _now() - ATTEMPT_WINDOW))
    if n >= settings["max_recovery_attempts"]:
        raise HealingError(f"Maximum recovery attempts reached ({n} in the last 30 minutes).", 429, "max_attempts")
    return target


def create(db: Session, service: Service, action: str, reason: str, mode: str,
           incident_id: int | None = None, status: str = "RUNNING", result: str | None = None) -> HealingAction:
    row = HealingAction(service_id=service.id, incident_id=incident_id, action_type=action, action_status=status,
                        reason=reason, execution_mode=mode, result=result,
                        completed_at=_now() if status == "REJECTED" else None)
    db.add(row)
    db.commit()
    db.refresh(row)
    log.info("AUDIT healing action id=%s service=%s action=%s mode=%s status=%s reason=%s",
             row.id, service.service_name, action, mode, status, reason)
    return row


def open_incident_for(db: Session, service_id: int) -> Incident | None:
    return db.scalars(select(Incident).where(Incident.service_id == service_id, Incident.status != "RESOLVED")
                      .order_by(Incident.created_at.desc())).first()


def action_event(a: HealingAction, service_name: str) -> dict:
    return {"id": a.id, "service": service_name, "action_type": a.action_type, "status": a.action_status,
            "mode": a.execution_mode, "result": a.result, "reason": a.reason}


async def verify(target: Target, timeout: float) -> bool:
    deadline = asyncio.get_event_loop().time() + timeout
    good = 0
    while asyncio.get_event_loop().time() < deadline:
        ok, _ = await deps.probe(target.url)
        good = good + 1 if ok else 0
        if good >= 2:
            return True
        await asyncio.sleep(VERIFY_INTERVAL)
    return False


async def run_action(action_id: int) -> None:
    def load():
        with SessionLocal() as db:
            a = db.get(HealingAction, action_id)
            cfg = runtime_settings.load(db)
            return a.action_type, a.service.service_name, cfg["action_timeout_seconds"], cfg["kill_switch"]

    action, name, timeout, killed = await asyncio.to_thread(load)
    target = target_for(name)
    ok, detail, verified = False, "service is not allowlisted", False
    if killed:
        detail = "Cancelled: the kill switch was engaged before the action started."
    elif target:
        try:
            ok, detail = await asyncio.wait_for(deps.executor.run(action, target), timeout)
        except asyncio.TimeoutError:
            ok, detail = False, f"timed out after {timeout}s"
        if ok:
            await asyncio.sleep(SETTLE_SECONDS.get(action, 0) * SETTLE_SCALE)
            verified = await verify(target, timeout)

    def finish():
        with SessionLocal() as db:
            a = db.get(HealingAction, action_id)
            svc = a.service
            a.completed_at = _now()
            if ok and verified:
                a.action_status, a.result = "SUCCESS", f"{detail}. Health verified (2 consecutive checks passed)."
                svc.status, svc.last_health_check = "healthy", _now()
                state.reset_after_recovery(svc.service_name, _now())
            elif ok:
                a.action_status, a.result = "FAILED", f"{detail}, but the service did not pass health checks within {timeout}s."
            else:
                a.action_status, a.result = "FAILED", detail
            db.commit()
            log.info("AUDIT healing action id=%s finished status=%s result=%s", a.id, a.action_status, a.result)
            return action_event(a, svc.service_name)

    event = await asyncio.to_thread(finish)
    manager.publish("healing_action", event)


def launch(action_id: int) -> None:
    t = asyncio.create_task(run_action(action_id))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


def plan_auto_actions(db: Session, settings: dict) -> tuple[list[int], list[dict]]:
    """Create automatic recovery actions for open HIGH/CRITICAL incidents. Returns (action ids to run, events)."""
    ids, events = [], []
    if not settings["auto_healing_enabled"] or settings["kill_switch"]:
        return ids, events
    incidents = db.scalars(select(Incident).where(Incident.status.in_(["OPEN", "INVESTIGATING"]),
                                                  Incident.severity.in_(["HIGH", "CRITICAL"]))).all()
    for inc in incidents:
        svc = inc.service
        outage_open = inc.incident_type != "SERVICE_UNAVAILABLE" and db.scalars(select(Incident).where(
            Incident.service_id == svc.id, Incident.incident_type == "SERVICE_UNAVAILABLE",
            Incident.status != "RESOLVED")).first()
        if outage_open:
            continue          # an outage incident already drives recovery; don't stack gentler actions on top of it
        if inc.incident_type == "SERVICE_UNAVAILABLE" and db.scalars(select(HealingAction).where(
                HealingAction.service_id == svc.id, HealingAction.action_status == "SUCCESS",
                HealingAction.started_at >= inc.created_at)).first():
            continue          # recovery already verified; wait for the incident to resolve
        ladder = LADDERS["unavailable" if inc.incident_type == "SERVICE_UNAVAILABLE" else "degraded"]
        attempts = db.scalar(select(func.count(HealingAction.id)).where(
            HealingAction.incident_id == inc.id, HealingAction.action_status != "REJECTED"))
        action = ladder[min(attempts, len(ladder) - 1)]
        reason = f"Incident #{inc.id} ({inc.incident_type}): {inc.description}"

        def reject_once(why: str) -> None:
            seen = db.scalar(select(func.count(HealingAction.id)).where(
                HealingAction.incident_id == inc.id, HealingAction.action_status == "REJECTED",
                HealingAction.action_type == action, HealingAction.result == why))
            if not seen:
                row = create(db, svc, action, reason, "AUTOMATIC", inc.id, "REJECTED", why)
                inc.status = "INVESTIGATING"
                db.commit()
                events.append({"type": "healing_action", "data": action_event(row, svc.service_name)})

        if ACTIONS[action][0] and settings["safe_mode"]:
            reject_once("Safe mode is on: this action disrupts the service and needs manual approval.")
            continue
        try:
            validate(db, svc, action, settings)
        except HealingError as exc:
            if exc.code == "max_attempts":
                reject_once(str(exc))
            continue
        row = create(db, svc, action, reason, "AUTOMATIC", inc.id)
        ids.append(row.id)
        events.append({"type": "healing_action", "data": action_event(row, svc.service_name)})
    return ids, events
