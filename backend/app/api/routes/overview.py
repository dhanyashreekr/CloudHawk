"""Dashboard aggregates computed from stored data (Milestone 6). No generated numbers."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.routes.incidents import incident_out
from app.core.config import get_settings
from app.database.session import get_db
from app.ml.engine import get_engine
from app.models import HealingAction, Incident, Metric, Prediction, Service
from app.monitoring import pipeline, state
from app.services import registry
from app.services import runtime_settings as rs

router = APIRouter(prefix="/overview", tags=["overview"])
LEVELS = ["LOW", "MODERATE", "HIGH", "CRITICAL"]
STATUS_SCORE = {"healthy": 100, "warning": 70, "critical": 30, "unknown": 50}


def effective_status(svc: Service) -> str:
    return "unknown" if registry.is_stale(svc) else svc.status


@router.get("/summary")
def summary(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    services, counts, scores, dist = [], {"healthy": 0, "warning": 0, "critical": 0, "unknown": 0}, [], dict.fromkeys(LEVELS, 0)
    dist["UNSCORED"] = 0
    for svc in db.scalars(select(Service).order_by(Service.service_name)):
        st = effective_status(svc)
        counts[st] += 1
        m = registry.latest_metric(db, svc.id)
        p = db.scalars(select(Prediction).where(Prediction.service_id == svc.id).order_by(Prediction.timestamp.desc()).limit(1)).first()
        if p and (now - p.timestamp).total_seconds() < 300:
            dist[p.risk_level] += 1
            scores.append(100 - p.risk_score)
        else:
            dist["UNSCORED"] += 1
            scores.append(STATUS_SCORE[st])
        services.append({"id": svc.id, "name": svc.service_name, "container_id": svc.container_id, "status": st,
                         "cpu": m.cpu_usage if m else None, "memory": m.memory_usage if m else None,
                         "response_ms": m.response_time if m else None,
                         "risk_score": p.risk_score if p else None, "risk_level": p.risk_level if p else None,
                         "anomaly_detected": p.anomaly_detected if p else None})

    since = now - timedelta(minutes=30)
    buckets: dict[datetime, dict[int, list[Metric]]] = defaultdict(lambda: defaultdict(list))
    for r in db.scalars(select(Metric).where(Metric.timestamp >= since).order_by(Metric.timestamp)):
        buckets[r.timestamp.replace(second=0, microsecond=0)][r.service_id].append(r)
    avg = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    series = []
    for t in sorted(buckets):
        rows = [r for per in buckets[t].values() for r in per]
        series.append({
            "time": t.isoformat(), "cpu": avg([r.cpu_usage for r in rows]), "memory": avg([r.memory_usage for r in rows]),
            "response_ms": avg([r.response_time for r in rows if r.response_time is not None]),
            "net_in": round(sum(avg([r.network_in for r in per]) for per in buckets[t].values()), 2),
            "net_out": round(sum(avg([r.network_out for r in per]) for per in buckets[t].values()), 2)})

    actions = dict(db.execute(select(HealingAction.action_status, func.count()).group_by(HealingAction.action_status)).all())
    recent = db.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(5)).all()
    s, eng = get_settings(), get_engine(get_settings().model_dir)
    srcs = [state.get(n).source for n in [x["name"] for x in services]]
    return {
        "summary": {"total_services": len(services), **counts,
                    "active_incidents": db.scalar(select(func.count(Incident.id)).where(Incident.status != "RESOLVED")),
                    "recovery_actions": sum(actions.values()), "recovery_success": actions.get("SUCCESS", 0),
                    "recovery_failed": actions.get("FAILED", 0),
                    "health_score": round(sum(scores) / len(scores)) if scores else None},
        "services": services, "risk_distribution": dist, "series": series,
        "recent_incidents": [incident_out(i).model_dump(mode="json") for i in recent],
        "system": {"collector_enabled": s.enable_collector, "last_tick": pipeline.info["last_tick"],
                   "source": next((x for x in srcs if x != "none"), "none"), "models_ready": eng.ready,
                   "model_version": eng.status()["model_version"], "interval_seconds": rs.load(db)["collection_interval_seconds"]},
    }


@router.get("/activity")
def activity(limit: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    items = []
    for i in db.scalars(select(Incident).order_by(Incident.created_at.desc()).limit(limit)):
        name = i.service.service_name
        items.append({"id": f"i{i.id}c", "type": "incident_created", "time": i.created_at, "severity": i.severity, "service": name,
                      "title": f"Incident #{i.id} opened: {i.incident_type.replace('_', ' ').lower()}", "detail": i.description})
        if i.resolved_at:
            items.append({"id": f"i{i.id}r", "type": "incident_resolved", "time": i.resolved_at, "severity": "INFO", "service": name,
                          "title": f"Incident #{i.id} resolved", "detail": i.resolution or ""})
    for a in db.scalars(select(HealingAction).order_by(HealingAction.started_at.desc()).limit(limit)):
        items.append({"id": f"a{a.id}:{a.action_status}", "type": "healing_action", "time": a.completed_at or a.started_at,
                      "severity": "HIGH" if a.action_status == "FAILED" else "INFO", "service": a.service.service_name,
                      "title": f"{a.action_type.replace('_', ' ')} {a.action_status.lower()} ({a.execution_mode.lower()})",
                      "detail": a.result or a.reason})
    items.sort(key=lambda x: x["time"], reverse=True)
    return items[:limit]
