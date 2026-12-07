from __future__ import annotations

import numpy as np

from app.ml.constants import ANOMALY_FEATURES, RISK_FEATURES, WINDOW


def _slope(y: np.ndarray) -> float:
    n = len(y)
    if n < 2:
        return 0.0
    x = np.arange(n, dtype=float)
    return float(((x - x.mean()) * (y - y.mean())).sum() / ((x - x.mean()) ** 2).sum())


def _third_diff(y: np.ndarray) -> float:
    k = max(1, len(y) // 3)
    return float(y[-k:].mean() - y[:k].mean())


def window_features(cpu, mem, disk, rt, err, anomalies, health_failures: int) -> dict[str, float]:
    """Features for ONE window of recent samples (oldest first). Uses past data only."""
    cpu, mem, rt, err = (np.asarray(a, dtype=float) for a in (cpu, mem, rt, err))
    return {
        "cpu_mean": float(cpu.mean()), "cpu_trend": _third_diff(cpu),
        "mem_mean": float(mem.mean()), "mem_trend": _third_diff(mem), "mem_growth": _slope(mem),
        "rt_mean": float(rt.mean()), "rt_trend": _third_diff(rt),
        "err_mean": float(err.mean()), "err_trend": _third_diff(err),
        "disk": float(np.asarray(disk, dtype=float)[-1]),
        "recent_anomalies": float(np.sum(anomalies)), "health_failures": float(health_failures),
    }


def rolling_features(df, anomaly_flags: np.ndarray, health_fail: np.ndarray, window: int = WINDOW):
    """Feature rows for every time step t >= window-1 of one episode."""
    rows, idx = [], []
    for t in range(window - 1, len(df)):
        sl = slice(t - window + 1, t + 1)
        rows.append(window_features(
            df["cpu"].values[sl], df["mem"].values[sl], df["disk"].values[sl], df["rt"].values[sl],
            df["err"].values[sl], anomaly_flags[sl], int(health_fail[sl].sum())))
        idx.append(t)
    return rows, idx


def to_matrix(rows: list[dict], names: list[str] = RISK_FEATURES) -> np.ndarray:
    return np.array([[r[n] for n in names] for r in rows], dtype=float)


def anomaly_matrix(df) -> np.ndarray:
    return df[ANOMALY_FEATURES].to_numpy(dtype=float)


Z_GUARD = 7.0


def anomaly_flags(pipe, rows: np.ndarray, threshold: float, mean: np.ndarray, std: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Hybrid detector. Flags a sample if the Isolation Forest score exceeds the threshold OR any
    metric is more than Z_GUARD standard deviations from its normal mean. The z-score guard exists
    because Isolation Forest scores saturate for a single extreme metric. Returns (flags, scores)."""
    scores = -pipe.score_samples(rows)
    z = np.abs((rows - mean) / std).max(axis=1)
    return ((scores > threshold) | (z > Z_GUARD)).astype(int), scores
