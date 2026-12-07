import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.targets import get_targets
from app.models import Service

log = logging.getLogger("cloudhawk.bootstrap")


def purge_seeded(db: Session) -> None:
    """Remove simulated seed services (Milestone 2 demo data) once real monitoring is on."""
    for svc in db.scalars(select(Service)).all():
        if (svc.meta or {}).get("seeded"):
            db.delete(svc)
    db.commit()


def register_targets(db: Session) -> None:
    for t in get_targets():
        svc = db.scalars(select(Service).where(Service.service_name == t.name)).first()
        meta = {"managed": True, "source": "prometheus", "url": t.url}
        if svc is None:
            db.add(Service(service_name=t.name, container_id=t.container, service_type="demo-workload", meta=meta))
        else:
            svc.container_id, svc.meta = t.container, meta
    db.commit()
    log.info("Registered monitored targets: %s", [t.name for t in get_targets()])
