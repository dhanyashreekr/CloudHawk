import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (healing, health, incidents, metrics, monitoring, overview, predictions, services,
                            settings as settings_routes, simulation, ws)
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.ml.engine import get_engine
from app.monitoring import pipeline
from app.services import bootstrap
from app.services.seed import seed_demo_data

settings = get_settings()
logging.basicConfig(level=settings.log_level)
log = logging.getLogger("cloudhawk")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = None
    try:
        with SessionLocal() as db:
            if settings.seed_demo_data:
                seed_demo_data(db)
            elif settings.enable_collector:
                bootstrap.purge_seeded(db)       # drop simulated Milestone 2 rows once real monitoring is on
            if settings.enable_collector:
                bootstrap.register_targets(db)
    except Exception:  # noqa: BLE001 - never block startup
        log.exception("Startup bootstrap failed")
    # Load models (training them first if none are saved) without blocking startup.
    asyncio.create_task(asyncio.to_thread(get_engine(settings.model_dir).ensure))
    if settings.enable_collector:
        task = asyncio.create_task(pipeline.run_forever())
    yield
    if task:
        task.cancel()


app = FastAPI(
    title="CloudHawk API",
    version="1.0.0",
    description="AI-powered cloud failure prediction and self-healing infrastructure.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list,
                   allow_methods=["GET", "POST", "PATCH"], allow_headers=["*"])
for r in (health.router, overview.router, services.router, metrics.router, monitoring.router, simulation.router, predictions.router, settings_routes.router,
          incidents.router, healing.router, ws.router):
    app.include_router(r, prefix="/api/v1")
