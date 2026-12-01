"""Initial DEMO data for the Milestone 1 dashboard skeleton.

Everything returned here is generated, not measured. It is replaced by real
collected metrics from Milestone 2/3 onward.
"""
import math
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter

router = APIRouter(prefix="/overview", tags=["overview"])

_SERVICES = [
    ("api-gateway", "demo-0001", "healthy", 34, 52, 118, 12),
    ("demo-workload", "demo-0002", "healthy", 41, 47, 96, 18),
    ("postgres", "demo-0003", "warning", 63, 71, 24, 9),
    ("auth-service", "demo-0004", "critical", 88, 83, 640, 71),
    ("cache", "demo-0005", "healthy", 22, 38, 8, 5),
]


@router.get("/demo")
def demo_overview() -> dict:
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    series = []
    for i in range(30):
        t = now - timedelta(minutes=29 - i)
        series.append(
            {
                "time": t.strftime("%H:%M"),
                "cpu": round(38 + 14 * math.sin(i / 4) + (i % 5), 1),
                "memory": round(52 + 6 * math.sin(i / 7) + i * 0.3, 1),
                "response_ms": round(110 + 35 * math.sin(i / 3) + i * 2, 1),
            }
        )
    services = [
        {
            "name": n, "container_id": c, "status": s,
            "cpu": cpu, "memory": mem, "response_ms": rt, "risk": risk,
        }
        for n, c, s, cpu, mem, rt, risk in _SERVICES
    ]
    counts = {k: sum(1 for s in services if s["status"] == k) for k in ("healthy", "warning", "critical")}
    return {
        "data_source": "initial-demo",
        "notice": "Generated demo data. Stored (simulated) services are on the Infrastructure page.",
        "summary": {
            "total_services": len(services),
            **counts,
            "active_incidents": 1,
            "recovery_actions": 0,
            "health_score": 78,
        },
        "services": services,
        "series": series,
    }
