"""Decision policy that turns model output + rules into one risk score and level.

  score = model_probability * 100
  + 10  if the anomaly detector flags the latest sample (capped at 100)
  floor 60 if the last health check failed
  floor 70 if the rule-based health check says CRITICAL (simple metric thresholds)
  floor 90 if >= 3 consecutive health-check failures

Level cut-offs are configurable (defaults: 30 / 60 / 80). The score is an uncalibrated model
estimate, not a guaranteed probability. An anomaly alone is not a predicted failure.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Thresholds:
    moderate: float = 30
    high: float = 60
    critical: float = 80


def level_for(score: float, t: Thresholds) -> str:
    if score >= t.critical:
        return "CRITICAL"
    if score >= t.high:
        return "HIGH"
    if score >= t.moderate:
        return "MODERATE"
    return "LOW"


def combine(model_prob: float, anomaly: bool, last_check_failed: bool, consecutive_failures: int,
            rule_status: str, t: Thresholds) -> tuple[float, str, list[str]]:
    score = model_prob * 100
    notes: list[str] = []
    if anomaly:
        score += 10
        notes.append("anomaly detector flagged the latest sample (+10)")
    if last_check_failed:
        score = max(score, 60)
        notes.append("latest health check failed (floor 60)")
    if rule_status == "critical":
        score = max(score, 70)
        notes.append("a metric is past its critical threshold (floor 70)")
    if consecutive_failures >= 3:
        score = max(score, 90)
        notes.append(f"{consecutive_failures} consecutive health-check failures (floor 90)")
    score = round(min(100.0, score), 1)
    return score, level_for(score, t), notes


SUGGESTED = {
    "LOW": "No action needed. Keep monitoring.",
    "MODERATE": "Watch this service. Check recent trends before it escalates.",
    "HIGH": "Investigate now. A non-disruptive action (reduce or restore load) may help.",
    "CRITICAL": "Recovery recommended. Approve an action on the Self-Healing page, or enable auto-healing.",
}
