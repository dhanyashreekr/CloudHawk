"""Inference engine: loads saved models, scores a service's recent metrics."""
from __future__ import annotations

import json
import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np

from app.ml import policy
from app.ml.constants import (ANOMALY_FEATURES, FEATURE_LABELS, FEATURE_UNITS, MIN_SAMPLES, RISK_FEATURES, WINDOW)
from app.ml.features import anomaly_flags, to_matrix, window_features
from app.ml.training import ANOMALY_FILE, EVAL_FILE, RISK_FILE, models_present, train_all

log = logging.getLogger("cloudhawk.ml")
DISCLAIMER = ("Risk scores are uncalibrated model estimates trained on synthetic data. Contributing metrics "
              "show which inputs deviate most from normal; they are not proof of cause.")


@dataclass
class Prediction:
    risk_score: float
    risk_level: str
    anomaly_detected: bool
    anomaly_score: float
    predicted_failure: bool
    model_probability: float
    explanation: str
    contributing_features: list[dict]
    suggested_action: str
    model_version: str


@dataclass
class Engine:
    model_dir: str
    anomaly: dict | None = None
    risk: dict | None = None
    evaluation: dict | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def ready(self) -> bool:
        return self.anomaly is not None and self.risk is not None

    def load(self) -> bool:
        d = Path(self.model_dir)
        if not models_present(d):
            return False
        self.anomaly = joblib.load(d / ANOMALY_FILE)
        self.risk = joblib.load(d / RISK_FILE)
        self.evaluation = json.loads((d / EVAL_FILE).read_text())
        return True

    def ensure(self) -> None:
        """Load models, training them first (synthetic data) if none are saved yet."""
        with self._lock:
            if self.ready:
                return
            if not self.load():
                log.warning("No saved models in %s - training on synthetic data", self.model_dir)
                train_all(self.model_dir)
                self.load()

    # ---- scoring -------------------------------------------------------------------------
    def anomaly_scores(self, rows: np.ndarray) -> np.ndarray:
        return -self.anomaly["model"].score_samples(rows)

    def status(self) -> dict:
        return {
            "ready": self.ready,
            "model_version": (self.risk or {}).get("version"),
            "anomaly_model": "StandardScaler + IsolationForest + z-score guard",
            "risk_model": "RandomForestClassifier",
            "trained_at": (self.evaluation or {}).get("trained_at"),
            "data_source": (self.evaluation or {}).get("data_source"),
            "window_samples": WINDOW,
            "horizon_samples": (self.evaluation or {}).get("horizon_samples"),
            "horizon_description": "failure within the next 30 collection samples (about 5 minutes at a 10 s interval)",
            "anomaly_default_threshold": (self.anomaly or {}).get("threshold"),
            "decision_threshold": (self.risk or {}).get("decision_threshold"),
            "disclaimer": DISCLAIMER,
        }

    def predict(self, history: list[dict], consecutive_failures: int, recent_failures: int,
                rule_status: str, thresholds: policy.Thresholds, anomaly_threshold: float | None = None,
                last_check_failed: bool = False) -> Prediction | None:
        """history: oldest-first list of dicts with cpu, mem, disk, rt, err."""
        if not self.ready or len(history) < MIN_SAMPLES:
            return None
        hist = history[-WINDOW:]
        raw = np.array([[h[f] for f in ANOMALY_FEATURES] for h in hist], dtype=float)
        thr = anomaly_threshold if anomaly_threshold is not None else self.anomaly["threshold"]
        flags, scores = anomaly_flags(self.anomaly["model"], raw, thr, self.anomaly["mean"], self.anomaly["std"])
        feats = window_features([h["cpu"] for h in hist], [h["mem"] for h in hist], [h["disk"] for h in hist],
                                [h["rt"] for h in hist], [h["err"] for h in hist], flags, recent_failures)
        prob = float(self.risk["model"].predict_proba(to_matrix([feats]))[0, 1])
        anomaly = bool(flags[-1])
        score, level, notes = policy.combine(prob, anomaly, last_check_failed, consecutive_failures, rule_status, thresholds)
        contrib = self._contributions(feats)
        predicted = prob >= self.risk["decision_threshold"] or consecutive_failures >= 3
        return Prediction(
            risk_score=score, risk_level=level, anomaly_detected=anomaly, anomaly_score=round(float(scores[-1]), 4),
            predicted_failure=predicted, model_probability=round(prob, 4),
            explanation=self._explain(score, level, anomaly, contrib, notes),
            contributing_features=contrib, suggested_action=policy.SUGGESTED[level],
            model_version=self.risk["version"])

    def _contributions(self, feats: dict) -> list[dict]:
        base, imp = self.risk["baseline"], self.risk["importances"]
        rows = []
        for f in RISK_FEATURES:
            z = (feats[f] - base["mean"][f]) / base["std"][f]
            rows.append({"feature": f, "label": FEATURE_LABELS[f], "value": round(feats[f], 2),
                         "unit": FEATURE_UNITS[f], "normal_mean": round(base["mean"][f], 2),
                         "deviation_sigma": round(float(z), 1), "weight": round(abs(z) * imp[f], 4)})
        rows.sort(key=lambda r: r["weight"], reverse=True)
        return rows[:4]

    @staticmethod
    def _explain(score, level, anomaly, contrib, notes) -> str:
        top = [c for c in contrib if abs(c["deviation_sigma"]) >= 2][:3]
        if top:
            parts = "; ".join(f"{c['label']} {c['value']}{c['unit']} ({c['deviation_sigma']:+.1f}σ from normal)" for c in top)
            text = f"Risk {score:.0f}/100 ({level}). Largest deviations: {parts}."
        else:
            text = f"Risk {score:.0f}/100 ({level}). No metric deviates strongly from its normal range."
        if anomaly:
            text += " The latest sample is flagged as unusual by the anomaly detector."
        if notes:
            text += " Policy: " + "; ".join(notes) + "."
        return text + " (Model estimate, not a guarantee.)"


_engine: Engine | None = None


def get_engine(model_dir: str) -> Engine:
    global _engine
    if _engine is None or _engine.model_dir != model_dir:
        _engine = Engine(model_dir)
    if not _engine.ready:
        _engine.load()          # cheap file check; picks models up once they exist
    return _engine
