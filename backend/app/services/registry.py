from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Metric, Service
from app.schemas.metric import MetricIngest
from app.services.health import STALE_AFTER_SECONDS, classify


def latest_metric(db: Session, service_id: int) -> Metric | None:
    return db.scalars(
        select(Metric).where(Metric.service_id == service_id).order_by(Metric.timestamp.desc()).limit(1)
    ).first()


def get_by_name(db: Session, name: str) -> Service | None:
    return db.scalars(select(Service).where(Service.service_name == name)).first()


def is_stale(service: Service) -> bool:
    if service.last_health_check is None:
        return True
    age = (datetime.now(timezone.utc) - service.last_health_check).total_seconds()
    return age > STALE_AFTER_SECONDS


def record_metric(db: Session, service: Service, data: MetricIngest) -> Metric:
    ts = data.timestamp or datetime.now(timezone.utc)
    metric = Metric(
        service_id=service.id, timestamp=ts, cpu_usage=data.cpu_usage, memory_usage=data.memory_usage,
        network_in=data.network_in, network_out=data.network_out, disk_usage=data.disk_usage,
        response_time=data.response_time, error_rate=data.error_rate,
    )
    db.add(metric)
    service.status = classify(data.cpu_usage, data.memory_usage, data.disk_usage,
                              data.error_rate, data.response_time)
    service.last_health_check = ts
    db.commit()
    db.refresh(metric)
    return metric
