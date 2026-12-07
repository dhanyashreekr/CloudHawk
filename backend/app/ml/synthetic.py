"""Synthetic infrastructure episodes.

IMPORTANT: this is generated data, not production data. Model metrics computed from
it describe performance on this synthetic distribution only.

Episode kinds
  normal  steady service with noise
  spike   short benign anomalies (CPU / latency / error bursts) that recover  -> anomaly, NOT failure
  partial degradation that peaks and recovers (e.g. healed in time)             -> no failure
  fail    gradual degradation (CPU, memory leak, latency, errors, health-check failures)
          that ends in a failure at step f

Labels: y[t] = 1 if a failure happens within the next HORIZON samples (t in [f-HORIZON, f]).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.constants import HORIZON


def _ar1(rng, n, mean, std, phi=0.8):
    e = rng.normal(0, std * np.sqrt(1 - phi ** 2), n)
    x = np.empty(n)
    x[0] = mean + rng.normal(0, std)
    for i in range(1, n):
        x[i] = mean + phi * (x[i - 1] - mean) + e[i]
    return x


def _base(rng, n):
    cpu = _ar1(rng, n, 28, 5)
    mem = _ar1(rng, n, 35, 2.5, phi=0.98)
    disk = rng.uniform(15, 60) + np.cumsum(rng.normal(0, 0.03, n))   # each episode = a different machine
    rt = 90 * np.exp(_ar1(rng, n, 0, 0.12, phi=0.6))
    err = np.abs(_ar1(rng, n, 0.3, 0.2, phi=0.5))
    health_fail = (rng.random(n) < 0.004).astype(int)
    return cpu, mem, disk, rt, err, health_fail


def make_episode(rng, kind: str, length: int = 260) -> tuple[pd.DataFrame, dict]:
    cpu, mem, disk, rt, err, hf = _base(rng, length)
    anomalous = np.zeros(length, dtype=bool)   # point-level ground truth for the anomaly detector
    fail_step = None

    if kind == "spike":
        for _ in range(rng.integers(1, 4)):
            s, d = int(rng.integers(30, length - 20)), int(rng.integers(3, 10))
            sl = slice(s, s + d)
            which = rng.choice(["cpu", "rt", "err"])
            if which == "cpu":
                cpu[sl] += rng.uniform(35, 55)
            elif which == "rt":
                rt[sl] *= rng.uniform(5, 10)
            else:
                err[sl] += rng.uniform(4, 9)
            anomalous[sl] = True

    elif kind in ("fail", "partial"):
        s0 = int(rng.integers(50, 140))
        r = int(rng.integers(40, 110))
        end = s0 + r
        k = rng.choice([1.0, 1.5, 2.0])
        t = np.arange(length)
        p = np.clip((t - s0) / r, 0, 1) ** k
        if kind == "partial":                       # peaks at 40-65% then recovers
            peak = rng.uniform(0.4, 0.65)
            p = np.minimum(p, peak)
            rec = int(rng.integers(10, 25))
            fade = np.clip(1 - (t - end) / rec, 0, 1)
            p = np.where(t > end, p * fade, p)
        modes = [m for m in ("cpu", "mem", "rt", "err") if rng.random() < 0.6] or [rng.choice(["cpu", "mem", "rt", "err"])]
        if "cpu" in modes:
            cpu += p * rng.uniform(40, 65)
        if "mem" in modes:
            mem += p * rng.uniform(35, 58)
        if "rt" in modes:
            rt *= 1 + p * rng.uniform(5, 20)
        if "err" in modes:
            err += p * rng.uniform(5, 25)
        anomalous |= p > 0.3
        if kind == "fail":
            late = np.clip((p - 0.85) / 0.15, 0, 1)
            hf = np.maximum(hf, (rng.random(length) < late * 0.6).astype(int))
            fail_step = end
            keep = end + 1
            cpu, mem, disk, rt, err, hf, anomalous = (a[:keep] for a in (cpu, mem, disk, rt, err, hf, anomalous))

    n = len(cpu)
    y = np.zeros(n, dtype=int)
    if fail_step is not None:
        y[max(0, fail_step - HORIZON): fail_step + 1] = 1
    df = pd.DataFrame({
        "cpu": np.clip(cpu, 0, 100), "mem": np.clip(mem, 0, 100), "disk": np.clip(disk, 0, 100),
        "rt": np.clip(rt, 1, None), "err": np.clip(err, 0, 100),
        "health_fail": hf, "anomalous": anomalous, "y": y,
    })
    return df, {"kind": kind, "fail_step": fail_step}


EPISODE_MIX = {"normal": 0.40, "spike": 0.20, "partial": 0.15, "fail": 0.25}


def make_dataset(seed: int, n_episodes: int, mix: dict[str, float] | None = None):
    rng = np.random.default_rng(seed)
    mix = mix or EPISODE_MIX
    kinds = rng.choice(list(mix), size=n_episodes, p=list(mix.values()))
    out = []
    for i, kind in enumerate(kinds):
        df, meta = make_episode(rng, str(kind))
        df["episode"] = i
        out.append((df, meta))
    return out
