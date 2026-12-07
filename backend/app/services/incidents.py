"""Incident rules. A condition must persist for `observation_window` consecutive samples."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import HealingAction, Incident, Metric, Prediction, Service
from app.monitoring.state import ServiceState

SEVERITY_ORDER = ["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
LATENCY_LIMIT_MS = 500


def _event(inc: Incident, svc: Service, kind: str, settings: dict) -> dict:
    notify = settings["notifications_enabled"] and SEVERITY_ORDER.index(inc.severity) >= SEVERITY_ORDER.index(settings["notify_min_severity"])
    return {"type": kind, "data": {"id": inc.id, "service": svc.service_name, "severity": inc.severity,
                                   "incident_type": inc.incident_type, "description": inc.description,
                                   "status": inc.status, "notify": notify}}


def open_incident(db: Session, svc: Service, itype: str, severity: str, description: str, settings: dict) -> dict | None:
    dup = db.scalars(select(Incident).where(Incident.service_id == svc.id, Incident.incident_type == itype,
                                            Incident.status != "RESOLVED")).first()
    if dup:
        return None                                   # duplicate prevention
    inc = Incident(service_id=svc.id, incident_type=itype, severity=severity, description=description)
    db.add(inc)
    db.commit()
    db.refresh(inc)
    return _event(inc, svc, "incident_created", settings)


def _recent(db: Session, model, svc: Service, st: ServiceState, k: int):
    q = select(model).where(model.service_id == svc.id).order_by(model.timestamp.desc()).limit(k)
    if st.window_start is not None:
        q = q.where(model.timestamp >= st.window_start)
    return db.scalars(q).all()


def evaluate(db: Session, svc: Service, st: ServiceState, settings: dict) -> list[dict]:
    k = settings["observation_window"]
    events = []
    if st.consecutive_failures >= k:
        e = open_incident(db, svc, "SERVICE_UNAVAILABLE", "CRITICAL",
                          f"{svc.service_name} failed {st.consecutive_failures} consecutive health checks.", settings)
        e and events.append(e)
    preds = _recent(db, Prediction, svc, st, k)
    if len(preds) >= k and all(p.risk_score >= settings["risk_threshold"] for p in preds):
        low = min(p.risk_score for p in preds)
        e = open_incident(db, svc, "HIGH_FAILURE_RISK", "CRITICAL" if low >= 90 else "HIGH",
                          f"Model risk score stayed at or above {settings['risk_threshold']:.0f} for {k} samples "
                          f"(latest {preds[0].risk_score:.0f}). This is an estimate, not a confirmed failure.", settings)
        e and events.append(e)
    if len(preds) >= k and all(p.anomaly_detected for p in preds):
        e = open_incident(db, svc, "SUSTAINED_ANOMALY", "LOW",
                          f"Anomaly detector flagged {k} consecutive samples as unusual.", settings)
        e and events.append(e)
    ms = _recent(db, Metric, svc, st, k)
    if len(ms) >= k and all((m.response_time or 0) >= LATENCY_LIMIT_MS for m in ms):
        e = open_incident(db, svc, "HIGH_LATENCY", "MEDIUM",
                          f"Response time stayed at or above {LATENCY_LIMIT_MS} ms for {k} samples.", settings)
        e and events.append(e)
    return events


def maybe_resolve(db: Session, svc: Service, st: ServiceState, settings: dict) -> list[dict]:
    """Resolve open incidents only after recovery is VERIFIED: k healthy probes in a row, k fresh
    predictions all below the risk threshold, and the service is not critical."""
    open_incs = db.scalars(select(Incident).where(Incident.service_id == svc.id, Incident.status != "RESOLVED")).all()
    if not open_incs:
        return []
    k = settings["observation_window"]
    if st.healthy_ticks < k or svc.status == "critical":
        return []
    preds = _recent(db, Prediction, svc, st, k)
    if len(preds) < k or any(p.risk_score >= settings["risk_threshold"] for p in preds):
        return []
    metrics = _recent(db, Metric, svc, st, k)
    events = []
    for inc in open_incs:
        # An incident only resolves once ITS OWN condition has cleared (prevents flapping while a ramp is ongoing).
        if inc.incident_type == "SUSTAINED_ANOMALY" and any(p.anomaly_detected for p in preds):
            continue
        if inc.incident_type == "HIGH_LATENCY" and any((m.response_time or 0) >= LATENCY_LIMIT_MS for m in metrics):
            continue
        act = db.scalars(select(HealingAction).where(HealingAction.service_id == svc.id,
                                                     HealingAction.action_status == "SUCCESS",
                                                     HealingAction.started_at >= inc.created_at)
                         .order_by(HealingAction.started_at.desc())).first()
        how = f" after {act.action_type} (action #{act.id})" if act else " without a recorded recovery action"
        inc.status, inc.resolved_at = "RESOLVED", datetime.now(timezone.utc)
        inc.resolution = f"Recovery verified{how}: {k} consecutive healthy checks and risk below {settings['risk_threshold']:.0f}."
        if act and act.incident_id is None:
            act.incident_id = inc.id
        db.commit()
        events.append(_event(inc, svc, "incident_resolved", settings))
    return events
