from fastapi import APIRouter

from app.core.config import get_settings
from app.core.targets import get_targets
from app.monitoring import pipeline, state

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


@router.get("/status")
def monitoring_status():
    s = get_settings()
    return {
        "collector_enabled": s.enable_collector,
        "interval_seconds": s.collection_interval_seconds,
        "prometheus_url": s.prometheus_url,
        "prometheus_reachable": pipeline.info["prometheus_ok"],
        "last_tick": pipeline.info["last_tick"],
        "ticks": pipeline.info["ticks"],
        "last_error": pipeline.info["last_error"],
        "targets": [{"name": t.name, "container": t.container, "url": t.url,
                     "source": state.get(t.name).source,
                     "consecutive_failures": state.get(t.name).consecutive_failures} for t in get_targets()],
    }
