"""Seed clearly-labelled SIMULATED services and metric history for development."""
import logging
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Metric, Service
from app.services.health import classify

log = logging.getLogger("cloudhawk.seed")

SEED = [
    ("demo-workload", "cloudhawk-demo-workload", "demo-workload", 35, 45, 90),
    ("api-gateway", "sim-api-gateway", "gateway", 30, 50, 120),
    ("cache", "sim-cache", "cache", 20, 40, 8),
    ("auth-service", "sim-auth-service", "application", 55, 60, 200),
]


def seed_demo_data(db: Session) -> None:
    if db.scalar(select(func.count(Service.id))):
        return
    now = datetime.now(timezone.utc)
    for idx, (name, cid, stype, cpu0, mem0, rt0) in enumerate(SEED):
        svc = Service(service_name=name, container_id=cid, service_type=stype,
                      meta={"seeded": True, "source": "simulated", "note": "Seeded demo data, not measured"})
        db.add(svc)
        db.flush()
        last = None
        for i in range(60):
            t = now - timedelta(minutes=59 - i)
            cpu = max(2, min(99, cpu0 + 10 * math.sin(i / 6 + idx) + (i % 4)))
            mem = max(2, min(99, mem0 + 4 * math.sin(i / 11 + idx) + i * 0.05))
            rt = max(1, rt0 + 25 * math.sin(i / 5 + idx))
            db.add(Metric(service_id=svc.id, timestamp=t, cpu_usage=round(cpu, 1), memory_usage=round(mem, 1),
                          network_in=round(40 + 20 * math.sin(i / 4 + idx), 1),
                          network_out=round(25 + 10 * math.cos(i / 4 + idx), 1),
                          disk_usage=round(40 + idx * 5, 1), response_time=round(rt, 1), error_rate=0.2))
            last = (t, cpu, mem, rt)
        svc.status = classify(last[1], last[2], 40 + idx * 5, 0.2, last[3])
        svc.last_health_check = last[0]
    db.commit()
    log.info("Seeded %d simulated services", len(SEED))
