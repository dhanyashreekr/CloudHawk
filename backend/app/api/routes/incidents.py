from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import HealingAction, Incident, Service
from app.schemas.ops import HealingOut, IncidentCreate, IncidentOut, IncidentPatch

router = APIRouter(prefix="/incidents", tags=["incidents"])


def incident_out(i: Incident) -> IncidentOut:
    o = IncidentOut.model_validate(i)
    o.service_name = i.service.service_name
    return o


def healing_out(a: HealingAction) -> HealingOut:
    o = HealingOut.model_validate(a)
    o.service_name = a.service.service_name
    if a.completed_at:
        o.duration_seconds = round((a.completed_at - a.started_at).total_seconds(), 1)
    return o


def _get(db: Session, incident_id: int) -> Incident:
    inc = db.get(Incident, incident_id)
    if not inc:
        raise HTTPException(404, f"Incident {incident_id} not found")
    return inc


@router.get("", response_model=list[IncidentOut])
def list_incidents(status: str | None = None, severity: str | None = None, service_id: int | None = None,
                   q: str | None = Query(default=None, max_length=100), limit: int = Query(200, ge=1, le=1000),
                   db: Session = Depends(get_db)):
    query = select(Incident).join(Service).order_by(Incident.created_at.desc()).limit(limit)
    if status:
        query = query.where(Incident.status == status.upper())
    if severity:
        query = query.where(Incident.severity == severity.upper())
    if service_id is not None:
        query = query.where(Incident.service_id == service_id)
    if q:
        like = f"%{q}%"
        query = query.where(or_(Incident.description.ilike(like), Incident.incident_type.ilike(like),
                                Service.service_name.ilike(like), Incident.resolution.ilike(like)))
    return [incident_out(i) for i in db.scalars(query)]


@router.get("/{incident_id}")
def get_incident(incident_id: int, db: Session = Depends(get_db)):
    inc = _get(db, incident_id)
    actions = db.scalars(select(HealingAction).where(HealingAction.incident_id == inc.id)
                         .order_by(HealingAction.started_at)).all()
    return {**incident_out(inc).model_dump(mode="json"), "healing_actions": [healing_out(a).model_dump(mode="json") for a in actions]}


@router.post("", response_model=IncidentOut, status_code=201)
def create_incident(body: IncidentCreate, db: Session = Depends(get_db)):
    svc = db.get(Service, body.service_id)
    if not svc:
        raise HTTPException(404, f"Service {body.service_id} not found")
    dup = db.scalars(select(Incident).where(Incident.service_id == svc.id, Incident.incident_type == body.incident_type,
                                            Incident.status != "RESOLVED")).first()
    if dup:
        raise HTTPException(409, f"An open '{body.incident_type}' incident already exists for this service (#{dup.id}).")
    inc = Incident(service_id=svc.id, incident_type=body.incident_type, severity=body.severity, description=body.description)
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return incident_out(inc)


@router.patch("/{incident_id}", response_model=IncidentOut)
def patch_incident(incident_id: int, body: IncidentPatch, db: Session = Depends(get_db)):
    inc = _get(db, incident_id)
    data = body.model_dump(exclude_unset=True)
    for k in ("severity", "description", "resolution"):
        if k in data and data[k] is not None:
            setattr(inc, k, data[k])
    if data.get("status"):
        inc.status = data["status"]
        if inc.status == "RESOLVED":
            inc.resolved_at = datetime.now(timezone.utc)
            inc.resolution = inc.resolution or "Resolved manually."
        else:
            inc.resolved_at = None
    db.commit()
    db.refresh(inc)
    return incident_out(inc)
