"""Glue between stored metrics and the ML engine."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.constants import WINDOW
from app.ml.engine import Prediction as Result
from app.ml.engine import get_engine
from app.models import Metric, Prediction, Service
from app.monitoring import state
from app.services import runtime_settings
from app.services.health import classify


def analyze(db: Session, svc: Service, store: bool) -> tuple[Result | None, Prediction | None]:
    """Score one service from its most recent metrics. Returns (result, stored_row)."""
    eng = get_engine(get_settings().model_dir)
    st = state.get(svc.service_name)
    q = select(Metric).where(Metric.service_id == svc.id).order_by(Metric.timestamp.desc()).limit(WINDOW)
    if st.window_start is not None:                 # after a verified recovery, ignore older samples
        q = q.where(Metric.timestamp >= st.window_start)
    rows = list(reversed(db.scalars(q).all()))
    hist = [{"cpu": r.cpu_usage, "mem": r.memory_usage, "disk": r.disk_usage if r.disk_usage is not None else 30.0,
             "rt": r.response_time if r.response_time is not None else 90.0, "err": r.error_rate} for r in rows]
    last = rows[-1] if rows else None
    rule = classify(last.cpu_usage, last.memory_usage, last.disk_usage, last.error_rate, last.response_time) if last else "healthy"
    cfg = runtime_settings.load(db)
    out = eng.predict(hist, st.consecutive_failures, state.recent_failures(svc.service_name), rule,
                      runtime_settings.thresholds(cfg), cfg["anomaly_threshold"],
                      last_check_failed=bool(st.recent) and not st.recent[-1])
    if out is None or not store:
        return out, None
    row = Prediction(
        service_id=svc.id, timestamp=datetime.now(timezone.utc), risk_score=out.risk_score, risk_level=out.risk_level,
        anomaly_detected=out.anomaly_detected, predicted_failure=out.predicted_failure, explanation=out.explanation,
        contributing_features={"top": out.contributing_features, "anomaly_score": out.anomaly_score,
                               "model_probability": out.model_probability, "suggested_action": out.suggested_action},
        model_version=out.model_version)
    db.add(row)
    db.commit()
    db.refresh(row)
    return out, row


def analyze_by_name(name: str) -> dict | None:
    from app.database.session import SessionLocal
    with SessionLocal() as db:
        svc = db.scalars(select(Service).where(Service.service_name == name)).first()
        if svc:
            out, _row = analyze(db, svc, store=True)
            if out is not None:
                return {"risk_score": round(out.risk_score, 1), "risk_level": out.risk_level,
                        "anomaly_detected": out.anomaly_detected}
    return None
