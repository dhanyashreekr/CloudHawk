from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Metric, Prediction, Service
from app.schemas.metric import MetricOut
from app.schemas.service import ServiceCreate, ServiceHealth, ServiceOut
from app.services import registry

router = APIRouter(prefix="/services", tags=["services"])


def _out(db: Session, svc: Service) -> ServiceOut:
    out = ServiceOut.model_validate(svc)
    m = registry.latest_metric(db, svc.id)
    out.latest_metric = MetricOut.model_validate(m) if m else None
    p = db.scalars(select(Prediction).where(Prediction.service_id == svc.id).order_by(Prediction.timestamp.desc()).limit(1)).first()
    if p:
        out.latest_risk_score, out.latest_risk_level, out.anomaly_detected = p.risk_score, p.risk_level, p.anomaly_detected
    return out


def _get_or_404(db: Session, service_id: int) -> Service:
    svc = db.get(Service, service_id)
    if not svc:
        raise HTTPException(404, f"Service {service_id} not found")
    return svc


@router.get("", response_model=list[ServiceOut])
def list_services(db: Session = Depends(get_db)):
    return [_out(db, s) for s in db.scalars(select(Service).order_by(Service.service_name))]


@router.post("", response_model=ServiceOut, status_code=201)
def register_service(body: ServiceCreate, db: Session = Depends(get_db)):
    svc = Service(service_name=body.service_name, container_id=body.container_id,
                  service_type=body.service_type, meta=body.meta)
    db.add(svc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A service with that name or container id already exists")
    db.refresh(svc)
    return _out(db, svc)


@router.get("/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, db: Session = Depends(get_db)):
    return _out(db, _get_or_404(db, service_id))


@router.get("/{service_id}/metrics", response_model=list[MetricOut])
def service_metrics(service_id: int, limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)):
    _get_or_404(db, service_id)
    rows = db.scalars(select(Metric).where(Metric.service_id == service_id)
                      .order_by(Metric.timestamp.desc()).limit(limit)).all()
    return list(reversed(rows))


@router.get("/{service_id}/health", response_model=ServiceHealth)
def service_health(service_id: int, db: Session = Depends(get_db)):
    svc = _get_or_404(db, service_id)
    m = registry.latest_metric(db, svc.id)
    stale = registry.is_stale(svc)
    return ServiceHealth(
        service_id=svc.id, service_name=svc.service_name,
        status="unknown" if stale else svc.status, last_health_check=svc.last_health_check,
        is_stale=stale, latest_metric=MetricOut.model_validate(m) if m else None,
    )
