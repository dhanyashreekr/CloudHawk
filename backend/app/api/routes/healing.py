"""Self-healing API. Recovery can only target allowlisted demo services with allowlisted actions;
there is no endpoint that accepts a command, a container name or a URL."""
import logging
import time
from collections import deque
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.routes.incidents import healing_out
from app.core.targets import get_targets
from app.database.session import get_db
from app.healing import engine as healing
from app.healing.executor import ACTIONS
from app.models import HealingAction, Service
from app.schemas.ops import ConfirmRequest, HealingOut, KillSwitchRequest, TriggerRequest
from app.services import runtime_settings as rs
from app.websocket.manager import manager

router = APIRouter(prefix="/healing", tags=["healing"])
audit = logging.getLogger("cloudhawk.audit")
_calls: deque = deque()


def rate_limit() -> None:
    """At most 20 sensitive healing commands per minute."""
    now = time.time()
    while _calls and now - _calls[0] > 60:
        _calls.popleft()
    if len(_calls) >= 20:
        raise HTTPException(429, "Too many healing commands. Slow down.")
    _calls.append(now)


@router.get("/status")
def status(db: Session = Depends(get_db)):
    s = rs.load(db)
    running = db.scalars(select(HealingAction).where(HealingAction.action_status.in_(["PENDING", "RUNNING"]))).all()
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    counts = dict(db.execute(select(HealingAction.action_status, func.count()).where(HealingAction.started_at >= since)
                             .group_by(HealingAction.action_status)).all())
    return {
        "auto_healing_enabled": s["auto_healing_enabled"], "kill_switch": s["kill_switch"], "safe_mode": s["safe_mode"],
        "mode": "disabled (kill switch)" if s["kill_switch"] else ("automatic" if s["auto_healing_enabled"] else "manual approval"),
        "recovery_cooldown_seconds": s["recovery_cooldown_seconds"], "max_recovery_attempts": s["max_recovery_attempts"],
        "observation_window": s["observation_window"], "risk_threshold": s["risk_threshold"],
        "allowed_services": [t.name for t in get_targets()],
        "allowed_actions": [{"action": a, "disruptive": d, "description": desc} for a, (d, desc) in ACTIONS.items()],
        "in_flight": [{"id": a.id, "service": a.service.service_name, "action_type": a.action_type} for a in running],
        "last_24h": counts,
    }


def _publish_status(db: Session) -> dict:
    out = status(db)
    manager.publish("healing_status", out)
    return out


@router.get("/actions", response_model=list[HealingOut])
def list_actions(service_id: int | None = None, status: str | None = None, limit: int = Query(100, ge=1, le=500),
                 db: Session = Depends(get_db)):
    q = select(HealingAction).order_by(HealingAction.started_at.desc()).limit(limit)
    if service_id is not None:
        q = q.where(HealingAction.service_id == service_id)
    if status:
        q = q.where(HealingAction.action_status == status.upper())
    return [healing_out(a) for a in db.scalars(q)]


@router.get("/actions/{action_id}", response_model=HealingOut)
def get_action(action_id: int, db: Session = Depends(get_db)):
    a = db.get(HealingAction, action_id)
    if not a:
        raise HTTPException(404, f"Action {action_id} not found")
    return healing_out(a)


@router.post("/actions/trigger", response_model=HealingOut, status_code=202, dependencies=[Depends(rate_limit)])
async def trigger(body: TriggerRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    if not body.confirm:
        raise HTTPException(400, "Confirmation required: send confirm=true to run a recovery action.")
    svc = db.get(Service, body.service_id)
    if not svc:
        raise HTTPException(404, f"Service {body.service_id} not found")
    try:
        healing.validate(db, svc, body.action_type, rs.load(db))
    except healing.HealingError as exc:
        audit.warning("AUDIT manual action REFUSED service=%s action=%s code=%s", svc.service_name, body.action_type, exc.code)
        raise HTTPException(exc.status, str(exc)) from exc
    inc = healing.open_incident_for(db, svc.id)
    row = healing.create(db, svc, body.action_type, body.reason, "MANUAL", inc.id if inc else None)
    manager.publish("healing_action", healing.action_event(row, svc.service_name))
    background.add_task(healing.run_action, row.id)
    return healing_out(row)


@router.post("/enable", dependencies=[Depends(rate_limit)])
def enable(body: ConfirmRequest, db: Session = Depends(get_db)):
    s = rs.load(db)
    if s["kill_switch"]:
        raise HTTPException(423, "Kill switch is engaged. Release it before enabling auto-healing.")
    if not body.confirm:
        raise HTTPException(400, "Confirmation required: send confirm=true to enable auto-healing.")
    rs.save(db, {"auto_healing_enabled": True})
    audit.warning("AUDIT auto-healing ENABLED")
    return _publish_status(db)


@router.post("/disable", dependencies=[Depends(rate_limit)])
def disable(db: Session = Depends(get_db)):
    rs.save(db, {"auto_healing_enabled": False})
    audit.warning("AUDIT auto-healing DISABLED")
    return _publish_status(db)


@router.post("/kill-switch", dependencies=[Depends(rate_limit)])
def kill_switch(body: KillSwitchRequest, db: Session = Depends(get_db)):
    rs.save(db, {"kill_switch": body.engaged, **({"auto_healing_enabled": False} if body.engaged else {})})
    audit.warning("AUDIT kill switch %s", "ENGAGED" if body.engaged else "RELEASED")
    return _publish_status(db)
