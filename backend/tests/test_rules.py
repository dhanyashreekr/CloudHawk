"""Milestone 9: pure-logic tests for the rules and maths everything else builds on (no database, no network)."""
import numpy as np

from app.ml.features import _slope, _third_diff, window_features
from app.ml.policy import Thresholds, combine, level_for
from app.services.health import CRITICAL, WARNING, classify

OK = dict(cpu=30, memory=40, disk=30, error_rate=0.3, response_ms=90)


def test_classify_healthy_baseline():
    assert classify(**OK) == "healthy"


def test_classify_boundaries_are_inclusive_for_every_metric():
    keys = {"cpu": "cpu", "memory": "memory", "disk": "disk", "error_rate": "error_rate", "response_ms": "response_ms"}
    for arg, key in keys.items():
        just_below_warn = classify(**{**OK, arg: WARNING[key] - 0.01})
        at_warn = classify(**{**OK, arg: WARNING[key]})
        just_below_crit = classify(**{**OK, arg: CRITICAL[key] - 0.01})
        at_crit = classify(**{**OK, arg: CRITICAL[key]})
        assert (just_below_warn, at_warn, just_below_crit, at_crit) == ("healthy", "warning", "warning", "critical"), arg


def test_classify_worst_metric_wins_and_none_means_zero():
    assert classify(cpu=95, memory=10, disk=None, error_rate=0, response_ms=None) == "critical"
    assert classify(cpu=80, memory=95, disk=None, error_rate=0, response_ms=None) == "critical"
    assert classify(cpu=10, memory=10, disk=None, error_rate=0, response_ms=None) == "healthy"


def test_level_for_uses_the_given_thresholds():
    t = Thresholds()
    assert [level_for(s, t) for s in (0, 29.9, 30, 59.9, 60, 79.9, 80, 100)] == [
        "LOW", "LOW", "MODERATE", "MODERATE", "HIGH", "HIGH", "CRITICAL", "CRITICAL"]
    assert level_for(50, Thresholds(10, 20, 40)) == "CRITICAL"          # user-configured cut-offs apply


def test_combine_plain_model_probability():
    score, level, notes = combine(0.12, False, False, 0, "healthy", Thresholds())
    assert (score, level, notes) == (12.0, "LOW", [])


def test_combine_anomaly_adds_ten_and_is_capped_at_100():
    assert combine(0.2, True, False, 0, "healthy", Thresholds())[0] == 30.0
    assert combine(0.97, True, False, 0, "healthy", Thresholds())[0] == 100.0


def test_combine_floors_apply_in_order_of_severity():
    t = Thresholds()
    assert combine(0.0, False, True, 1, "healthy", t)[:2] == (60.0, "HIGH")          # failed health check
    assert combine(0.0, False, False, 0, "critical", t)[:2] == (70.0, "HIGH")        # metric past critical
    s, lvl, notes = combine(0.0, False, True, 3, "critical", t)                       # 3 consecutive failures
    assert (s, lvl) == (90.0, "CRITICAL") and len(notes) == 3


def test_combine_floor_never_lowers_a_higher_model_score():
    assert combine(0.95, False, True, 0, "critical", Thresholds())[0] == 95.0


def test_slope_of_a_straight_line_and_degenerate_input():
    assert abs(_slope(np.array([1.0, 3.0, 5.0, 7.0])) - 2.0) < 1e-9
    assert _slope(np.array([5.0])) == 0.0
    assert _slope(np.array([4.0, 4.0, 4.0])) == 0.0


def test_third_diff_compares_last_third_with_first_third():
    assert _third_diff(np.array([10, 10, 10, 20, 20, 20], dtype=float)) == 10.0
    assert _third_diff(np.array([5.0])) == 0.0


def test_window_features_reports_growth_and_counts():
    n = 12
    f = window_features(cpu=[30] * n, mem=list(range(40, 40 + n)), disk=[31] * n, rt=[80] * n, err=[0.3] * n,
                        anomalies=[0] * 9 + [1, 1, 0], health_failures=2)
    assert abs(f["mem_growth"] - 1.0) < 1e-9 and f["mem_trend"] > 0
    assert f["cpu_trend"] == 0 and f["disk"] == 31
    assert f["recent_anomalies"] == 2 and f["health_failures"] == 2
