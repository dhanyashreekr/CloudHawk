import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.ml.engine import get_engine
from app.ml.training import EVAL_FILE
from app.models import Prediction, Service
from app.schemas.prediction import AnalyzeRequest, AnalyzeResult, PredictionOut
from app.services import analysis

router = APIRouter(prefix="/predictions", tags=["predictions"])


def _out(p: Prediction, name: str | None) -> PredictionOut:
    o = PredictionOut.model_validate(p)
    o.service_name = name
    return o


@router.get("", response_model=list[PredictionOut])
def list_predictions(service_id: int | None = None, limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)):
    q = select(Prediction, Service.service_name).join(Service).order_by(Prediction.timestamp.desc()).limit(limit)
    if service_id is not None:
        q = q.where(Prediction.service_id == service_id)
    return [_out(p, n) for p, n in db.execute(q)]


@router.get("/latest", response_model=list[PredictionOut])
def latest(db: Session = Depends(get_db)):
    out = []
    for svc in db.scalars(select(Service).order_by(Service.service_name)):
        p = db.scalars(select(Prediction).where(Prediction.service_id == svc.id)
                       .order_by(Prediction.timestamp.desc()).limit(1)).first()
        if p:
            out.append(_out(p, svc.service_name))
    return out


@router.get("/model-status")
def model_status():
    return get_engine(get_settings().model_dir).status()


@router.get("/evaluation")
def evaluation():
    f = Path(get_settings().model_dir) / EVAL_FILE
    if not f.exists():
        raise HTTPException(404, "No evaluation report yet. Models have not been trained.")
    return json.loads(f.read_text())


@router.post("/analyze", response_model=AnalyzeResult)
def analyze_now(body: AnalyzeRequest, db: Session = Depends(get_db)):
    svc = db.get(Service, body.service_id)
    if not svc:
        raise HTTPException(404, f"Service {body.service_id} not found")
    if not get_engine(get_settings().model_dir).ready:
        raise HTTPException(503, "Models are not available yet.")
    out, _ = analysis.analyze(db, svc, store=False)
    if out is None:
        raise HTTPException(409, "Not enough metric history yet (need at least 5 samples).")
    return AnalyzeResult(service_id=svc.id, service_name=svc.service_name, timestamp=datetime.now(timezone.utc),
                         **{k: getattr(out, k) for k in ("risk_score", "risk_level", "anomaly_detected", "anomaly_score",
                                                          "predicted_failure", "model_probability", "explanation",
                                                          "contributing_features", "suggested_action", "model_version")})


@router.get("/{service_id}", response_model=list[PredictionOut])
def service_predictions(service_id: int, limit: int = Query(100, ge=1, le=1000), db: Session = Depends(get_db)):
    svc = db.get(Service, service_id)
    if not svc:
        raise HTTPException(404, f"Service {service_id} not found")
    rows = db.scalars(select(Prediction).where(Prediction.service_id == service_id)
                      .order_by(Prediction.timestamp.desc()).limit(limit)).all()
    return [_out(p, svc.service_name) for p in reversed(rows)]
