import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import health, metrics, overview, services
from app.core.config import get_settings
from app.database.session import SessionLocal
from app.services.seed import seed_demo_data

settings = get_settings()
logging.basicConfig(level=settings.log_level)

log = logging.getLogger("cloudhawk")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.seed_demo_data:
        try:
            with SessionLocal() as db:
                seed_demo_data(db)
        except Exception:  # noqa: BLE001 - never block startup on seeding
            log.exception("Demo seeding failed")
    yield


app = FastAPI(
    title="CloudHawk API",
    version=settings.app_version,
    description="AI-powered cloud failure prediction and self-healing infrastructure.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api/v1")
app.include_router(overview.router, prefix="/api/v1")
app.include_router(services.router, prefix="/api/v1")
app.include_router(metrics.router, prefix="/api/v1")
