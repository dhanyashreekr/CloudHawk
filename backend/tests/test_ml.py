import numpy as np
import pytest

from app.ml import policy
from app.ml.constants import HORIZON, RISK_FEATURES, WINDOW
from app.ml.engine import Engine
from app.ml.features import rolling_features, window_features
from app.ml.synthetic import make_dataset, make_episode


def test_synthetic_labels_only_cover_the_horizon_before_failure():
    rng = np.random.default_rng(1)
    for _ in range(5):
        df, meta = make_episode(rng, "fail")
        f = meta["fail_step"]
        assert len(df) == f + 1                                   # truncated at the failure
        assert df["y"].sum() == min(f + 1, HORIZON + 1)
        assert df["y"].iloc[f] == 1 and df["y"].iloc[: max(0, f - HORIZON)].sum() == 0


def test_benign_episodes_have_no_failure_label_but_spikes_are_anomalous():
    rng = np.random.default_rng(2)
    for kind in ("normal", "spike", "partial"):
        df, meta = make_episode(rng, kind)
        assert df["y"].sum() == 0 and meta["fail_step"] is None
    spike, _ = make_episode(rng, "spike")
    assert spike["anomalous"].any()                               # anomaly is NOT the same as failure


def test_features_use_only_past_samples():
    rng = np.random.default_rng(3)
    df, _ = make_episode(rng, "fail")
    flags, hf = np.zeros(len(df), dtype=int), df["health_fail"].values
    t = 100
    rows_a, idx = rolling_features(df, flags, hf)
    df2 = df.copy()
    df2.loc[t + 1:, ["cpu", "mem", "rt", "err"]] = 999              # change the FUTURE
    rows_b, _ = rolling_features(df2, flags, hf)
    k = idx.index(t)
    assert rows_a[k] == rows_b[k]


def test_window_features_shape():
    f = window_features([10] * 12, [20 + i for i in range(12)], [30] * 12, [100] * 12, [0.1] * 12, [0] * 12, 0)
    assert set(f) == set(RISK_FEATURES)
    assert f["mem_growth"] == pytest.approx(1.0) and f["mem_trend"] > 0 and f["cpu_trend"] == 0


def test_dataset_is_reproducible():
    a = make_dataset(5, 4)
    b = make_dataset(5, 4)
    assert all(x[0].equals(y[0]) for x, y in zip(a, b))


def test_policy_levels_and_floors():
    t = policy.Thresholds()
    assert [policy.level_for(s, t) for s in (0, 29.9, 30, 59.9, 60, 79.9, 80, 100)] == \
        ["LOW", "LOW", "MODERATE", "MODERATE", "HIGH", "HIGH", "CRITICAL", "CRITICAL"]
    score, level, _ = policy.combine(0.05, False, False, 0, "healthy", t)
    assert (score, level) == (5.0, "LOW")
    assert policy.combine(0.05, True, False, 0, "healthy", t)[0] == 15.0          # anomaly alone stays low
    assert policy.combine(0.05, False, True, 1, "healthy", t)[0] == 60            # failed health check floor
    assert policy.combine(0.05, False, True, 3, "healthy", t)[1] == "CRITICAL"    # 3 consecutive failures
    assert policy.combine(0.99, True, False, 0, "healthy", t)[0] == 100           # capped
    custom = policy.Thresholds(10, 20, 30)
    assert policy.combine(0.25, False, False, 0, "healthy", custom)[1] == "HIGH"  # thresholds configurable


def hist(n=12, cpu=28, mem=35, rt=90, err=0.3, slope=(0, 0, 0)):
    return [{"cpu": cpu + slope[0] * i, "mem": mem + slope[1] * i, "disk": 30, "rt": rt + slope[2] * i, "err": err} for i in range(n)]


def engine(models):
    e = Engine(models)
    assert e.load()
    return e


def test_engine_normal_degrading_and_spike(models):
    e, t = engine(models), policy.Thresholds()
    normal = e.predict(hist(), 0, 0, "healthy", t)
    assert normal.risk_level == "LOW" and not normal.anomaly_detected
    bad = e.predict(hist(slope=(3, 2, 60)), 0, 0, "critical", t)
    assert bad.risk_score > normal.risk_score + 40 and bad.risk_level in ("HIGH", "CRITICAL")
    assert bad.contributing_features and "not a guarantee" in bad.explanation.lower()
    spike = e.predict(hist(11) + [{"cpu": 90, "mem": 35, "disk": 30, "rt": 90, "err": 0.3}], 0, 0, "warning", t)
    assert spike.anomaly_detected and not spike.predicted_failure          # anomaly != predicted failure


def test_engine_needs_enough_history(models):
    assert engine(models).predict(hist(4), 0, 0, "healthy", policy.Thresholds()) is None


def test_consecutive_failures_force_high_risk(models):
    p = engine(models).predict(hist(), 3, 3, "healthy", policy.Thresholds(), last_check_failed=True)
    assert p.risk_score >= 90 and p.predicted_failure


def test_evaluation_report_is_complete_and_honest(models):
    import json
    from pathlib import Path
    rep = json.loads((Path(models) / "evaluation.json").read_text())
    assert "synthetic" in rep["data_source"].lower()
    for key in ("anomaly_detector", "risk_model"):
        m = rep[key]["metrics"]
        assert {"precision", "recall", "f1", "confusion_matrix"} <= set(m)
        assert set(m["confusion_matrix"]) == {"tn", "fp", "fn", "tp"}
    sp = rep["risk_model"]["metrics"]["split"]
    assert sp["train"]["episodes"] + sp["val"]["episodes"] + sp["test"]["episodes"] == 120   # split by whole episodes
    assert sp["test"]["episodes"] > 0 and rep["horizon_samples"] == HORIZON and rep["window_samples"] == WINDOW


def test_model_files_are_versioned(models):
    import joblib
    from pathlib import Path
    for f in ("anomaly_model.joblib", "risk_model.joblib"):
        assert joblib.load(Path(models) / f)["version"].startswith("1.0.0")
