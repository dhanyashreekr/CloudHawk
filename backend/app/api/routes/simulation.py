"""Metric simulation: controls the DEMO WORKLOAD only. Targets come from the allowlist; the
frontend can never send a URL, container name or command."""
import logging
import time
from collections import deque

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.targets import Target, get_targets, target_for
from app.database.session import get_db
from app.deps import deps
from datetime import datetime, timezone

from sqlalchemy import select

from app.models import Incident, Service
from app.monitoring import state
from app.schemas import simulation as sch

router = APIRouter(prefix="/simulation", tags=["simulation"])
audit = logging.getLogger("cloudhawk.audit")
_calls: deque = deque()


def rate_limit() -> None:
    """Sensitive-action limiter: at most 30 simulation commands per minute."""
    now = time.time()
    while _calls and now - _calls[0] > 60:
        _calls.popleft()
    if len(_calls) >= 30:
        raise HTTPException(429, "Too many simulation commands. Slow down.")
    _calls.append(now)


def _target(db: Session, service_id: int) -> Target:
    svc = db.get(Service, service_id)
    if not svc:
        raise HTTPException(404, f"Service {service_id} not found")
    t = target_for(svc.service_name)
    if t is None:
        raise HTTPException(403, f"'{svc.service_name}' is not an allowlisted demo service")
    return t


async def _send(target: Target, path: str, body: dict | None, what: str) -> dict:
    audit.info("AUDIT simulation %s on %s", what, target.name)
    try:
        return await deps.admin_call(target, path, body)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(502, f"Could not reach {target.name}: {type(exc).__name__}") from exc


@router.get("/status")
async def status():
    out = []
    for t in get_targets():
        try:
            out.append({"service": t.name, "reachable": True, **await deps.admin_call(t, "/admin/state", None, "GET")})
        except Exception:  # noqa: BLE001
            out.append({"service": t.name, "reachable": False})
    return {"targets": out}


@router.post("/cpu-load", dependencies=[Depends(rate_limit)])
async def cpu_load(b: sch.CpuLoad, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/cpu", {"level": b.level, "duration": b.duration}, f"cpu-load {b.level}%")


@router.post("/memory", dependencies=[Depends(rate_limit)])
async def memory(b: sch.MemoryLoad, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/memory", {"mb": b.mb, "duration": b.duration}, f"memory {b.mb}MB")


@router.post("/latency", dependencies=[Depends(rate_limit)])
async def latency(b: sch.Latency, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/latency", {"ms": b.ms, "duration": b.duration}, f"latency {b.ms}ms")


@router.post("/failure", dependencies=[Depends(rate_limit)])
async def failure(b: sch.Failure, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/fail", {"duration": b.duration}, "failure")


@router.post("/degrade", dependencies=[Depends(rate_limit)])
async def degrade(b: sch.Degrade, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/ramp",
                       {"duration": b.duration, "end_in_failure": b.end_in_failure}, "degrade ramp")


@router.post("/recovery", dependencies=[Depends(rate_limit)])
async def recovery(b: sch.Recovery, db: Session = Depends(get_db)):
    return await _send(_target(db, b.service_id), "/admin/recover", None, "recovery")


@router.post("/reset", dependencies=[Depends(rate_limit)])
async def reset(db: Session = Depends(get_db)):
    """Demo reset: clear every injected fault, forget in-memory probe state and close open incidents.
    Stored history is kept."""
    results = []
    for t in get_targets():
        try:
            await deps.admin_call(t, "/admin/recover", None)
            results.append({"service": t.name, "reset": True})
        except Exception:  # noqa: BLE001
            results.append({"service": t.name, "reset": False})
    state.clear_all()
    n = 0
    for inc in db.scalars(select(Incident).where(Incident.status != "RESOLVED")).all():
        inc.status, inc.resolved_at, inc.resolution = "RESOLVED", datetime.now(timezone.utc), "Closed by demo reset."
        n += 1
    db.commit()
    audit.info("AUDIT simulation reset: %d incidents closed", n)
    return {"targets": results, "incidents_closed": n}
