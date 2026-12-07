"""Training pipeline for both models. Run: python scripts/train_model.py"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.constants import ANOMALY_FEATURES, HORIZON, MODEL_VERSION, RISK_FEATURES, WINDOW
from app.ml.features import anomaly_flags, anomaly_matrix, rolling_features, to_matrix
from app.ml.synthetic import make_dataset

log = logging.getLogger("cloudhawk.ml")
ANOMALY_FILE, RISK_FILE, EVAL_FILE = "anomaly_model.joblib", "risk_model.joblib", "evaluation.json"


def _cm(y, p) -> dict:
    tn, fp, fn, tp = confusion_matrix(y, p, labels=[0, 1]).ravel()
    return {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)}


def _prf(y, p) -> dict:
    return {"precision": round(float(precision_score(y, p, zero_division=0)), 4),
            "recall": round(float(recall_score(y, p, zero_division=0)), 4),
            "f1": round(float(f1_score(y, p, zero_division=0)), 4)}


def train_anomaly(seed: int = 42, scale: float = 1.0):
    train = make_dataset(seed, int(200 * scale), {"normal": 1.0})
    X_train = pd.concat([d for d, _ in train])
    pipe = Pipeline([("scale", StandardScaler()),
                     ("forest", IsolationForest(n_estimators=200, contamination="auto", random_state=seed))])
    pipe.fit(anomaly_matrix(X_train))
    Xm = anomaly_matrix(X_train)
    mean, std = Xm.mean(axis=0), np.where(Xm.std(axis=0) == 0, 1e-6, Xm.std(axis=0))
    threshold = float(np.percentile(-pipe.score_samples(Xm), 99.5))   # ~0.5 % forest false alarms on normal data

    test = pd.concat([d for d, _ in make_dataset(seed + 1, max(20, int(150 * scale)))])
    pred, _ = anomaly_flags(pipe, anomaly_matrix(test), threshold, mean, std)
    truth = test["anomalous"].astype(int).values
    metrics = {**_prf(truth, pred), "confusion_matrix": _cm(truth, pred),
               "test_rows": int(len(test)), "positive_rows": int(truth.sum()),
               "note": "Point-level detection on a synthetic test set (spikes + degradation phases)."}
    artifact = {"model": pipe, "features": ANOMALY_FEATURES, "threshold": threshold,
                "mean": mean, "std": std, "version": MODEL_VERSION}
    return artifact, metrics, artifact


def _build_rows(episodes, art):
    X, y, groups = [], [], []
    for df, _ in episodes:
        flags, _ = anomaly_flags(art["model"], anomaly_matrix(df), art["threshold"], art["mean"], art["std"])
        rows, idx = rolling_features(df, flags, df["health_fail"].values)
        X.extend(rows)
        y.extend(df["y"].values[idx])
        groups.extend([int(df["episode"].iloc[0])] * len(idx))
    return X, np.array(y), np.array(groups)


def train_risk(anomaly_art, seed: int = 7, scale: float = 1.0):
    episodes = make_dataset(seed, max(60, int(600 * scale)))
    ids = np.arange(len(episodes))
    np.random.default_rng(seed).shuffle(ids)                      # split by EPISODE, never by row
    n_tr, n_va = int(0.6 * len(ids)), int(0.15 * len(ids))
    parts = {"train": ids[:n_tr], "val": ids[n_tr:n_tr + n_va], "test": ids[n_tr + n_va:]}
    data = {k: _build_rows([episodes[i] for i in v], anomaly_art) for k, v in parts.items()}
    Xtr, ytr, _ = data["train"]
    clf = RandomForestClassifier(n_estimators=150, max_depth=10, min_samples_leaf=5,
                                 class_weight="balanced_subsample", n_jobs=-1, random_state=seed)
    clf.fit(to_matrix(Xtr), ytr)

    Xva, yva, _ = data["val"]
    pva = clf.predict_proba(to_matrix(Xva))[:, 1]
    cands = np.linspace(0.2, 0.9, 36)
    best = max(cands, key=lambda t: f1_score(yva, (pva >= t).astype(int), zero_division=0))

    Xte, yte, _ = data["test"]
    pte = clf.predict_proba(to_matrix(Xte))[:, 1]
    pred = (pte >= best).astype(int)
    normal_rows = [r for r, lab in zip(Xtr, ytr) if lab == 0]
    nm = pd.DataFrame(normal_rows)
    baseline = {"mean": nm.mean().to_dict(), "std": nm.std().replace(0, 1e-6).to_dict()}
    metrics = {**_prf(yte, pred), "roc_auc": round(float(roc_auc_score(yte, pte)), 4),
               "confusion_matrix": _cm(yte, pred), "decision_threshold": round(float(best), 3),
               "split": {k: {"episodes": int(len(v)), "rows": int(len(data[k][1])), "positives": int(data[k][1].sum())}
                         for k, v in parts.items()},
               "note": "Test set = unseen synthetic episodes. Scores are uncalibrated model outputs."}
    artifact = {"model": clf, "features": RISK_FEATURES, "decision_threshold": float(best),
                "baseline": baseline, "importances": dict(zip(RISK_FEATURES, clf.feature_importances_.tolist())),
                "version": MODEL_VERSION}
    return artifact, metrics


def train_all(model_dir: str | Path, scale: float = 1.0) -> dict:
    out = Path(model_dir)
    out.mkdir(parents=True, exist_ok=True)
    a_art, a_met, _ = train_anomaly(scale=scale)
    r_art, r_met = train_risk(a_art, scale=scale)
    joblib.dump(a_art, out / ANOMALY_FILE)
    joblib.dump(r_art, out / RISK_FILE)
    report = {
        "model_version": MODEL_VERSION, "trained_at": datetime.now(timezone.utc).isoformat(),
        "data_source": "synthetic (generated by app/ml/synthetic.py); not real production data",
        "window_samples": WINDOW, "horizon_samples": HORIZON,
        "anomaly_detector": {"algorithm": "StandardScaler + IsolationForest + z-score guard", "features": ANOMALY_FEATURES,
                             "score_threshold": round(a_art["threshold"], 4), "z_score_guard": 7.0, "metrics": a_met},
        "risk_model": {"algorithm": "RandomForestClassifier", "features": RISK_FEATURES, "metrics": r_met},
    }
    (out / EVAL_FILE).write_text(json.dumps(report, indent=2))
    log.info("Models trained and saved to %s", out)
    return report


def models_present(model_dir: str | Path) -> bool:
    d = Path(model_dir)
    return all((d / f).exists() for f in (ANOMALY_FILE, RISK_FILE, EVAL_FILE))
