"""Simple rule-based health status.

This is a temporary, transparent rule set so the dashboard has a status before
the AI engine exists (Milestone 4). It is NOT a prediction.
"""

WARNING = {"cpu": 75, "memory": 75, "disk": 85, "error_rate": 3, "response_ms": 500}
CRITICAL = {"cpu": 90, "memory": 90, "disk": 95, "error_rate": 10, "response_ms": 1000}
STALE_AFTER_SECONDS = 120


def classify(cpu: float, memory: float, disk: float | None, error_rate: float, response_ms: float | None) -> str:
    values = {"cpu": cpu, "memory": memory, "disk": disk or 0, "error_rate": error_rate,
              "response_ms": response_ms or 0}
    if any(values[k] >= CRITICAL[k] for k in values):
        return "critical"
    if any(values[k] >= WARNING[k] for k in values):
        return "warning"
    return "healthy"
