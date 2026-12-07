from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models import Metric, Service
from app.schemas.metric import IngestResult, MetricIngest, MetricOut
from app.services import registry

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.post("/ingest", response_model=IngestResult, status_code=201)
def ingest(body: MetricIngest, db: Session = Depends(get_db)):
    svc = registry.get_by_name(db, body.service_name)
    if not svc:
        raise HTTPException(404, f"Unknown service '{body.service_name}'. Register it first.")
    metric = registry.record_metric(db, svc, body)
    return IngestResult(metric=MetricOut.model_validate(metric), service_status=svc.status)


@router.get("", response_model=list[MetricOut])
def list_metrics(service_id: int | None = None, limit: int = Query(100, ge=1, le=1000),
                 db: Session = Depends(get_db)):
    q = select(Metric).order_by(Metric.timestamp.desc()).limit(limit)
    if service_id is not None:
        q = q.where(Metric.service_id == service_id)
    return db.scalars(q).all()


@router.get("/latest", response_model=list[MetricOut])
def latest(db: Session = Depends(get_db)):
    out = []
    for sid in db.scalars(select(Service.id)):
        m = registry.latest_metric(db, sid)
        if m:
            out.append(m)
    return out


def _downsample(rows: list[Metric], max_points: int) -> list[Metric]:
    """Average consecutive rows into at most max_points buckets (keeps long ranges fast to draw)."""
    if len(rows) <= max_points:
        return rows
    size = -(-len(rows) // max_points)
    out = []
    for i in range(0, len(rows), size):
        chunk = rows[i:i + size]
        avg = lambda vals: (sum(vals) / len(vals)) if vals else None
        out.append(Metric(
            id=chunk[0].id, service_id=chunk[0].service_id, timestamp=chunk[len(chunk) // 2].timestamp,
            cpu_usage=avg([r.cpu_usage for r in chunk]), memory_usage=avg([r.memory_usage for r in chunk]),
            network_in=avg([r.network_in for r in chunk]), network_out=avg([r.network_out for r in chunk]),
            disk_usage=avg([r.disk_usage for r in chunk if r.disk_usage is not None]),
            response_time=avg([r.response_time for r in chunk if r.response_time is not None]),
            error_rate=avg([r.error_rate for r in chunk])))
    return out


@router.get("/history", response_model=list[MetricOut])
def history(service_id: int, minutes: int = Query(60, ge=1, le=1440), max_points: int | None = Query(None, ge=10, le=2000),
            db: Session = Depends(get_db)):
    if not db.get(Service, service_id):
        raise HTTPException(404, f"Service {service_id} not found")
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    rows = list(db.scalars(select(Metric).where(Metric.service_id == service_id, Metric.timestamp >= since)
                           .order_by(Metric.timestamp)).all())
    return _downsample(rows, max_points) if max_points else rows
