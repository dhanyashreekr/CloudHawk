from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.metric import MetricOut


class ServiceCreate(BaseModel):
    service_name: str = Field(min_length=2, max_length=100, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
    container_id: str | None = Field(default=None, max_length=100)
    service_type: str = Field(default="application", max_length=50)
    meta: dict = Field(default_factory=dict)


class ServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_name: str
    container_id: str | None
    service_type: str
    status: str
    created_at: datetime
    updated_at: datetime
    last_health_check: datetime | None
    meta: dict
    latest_metric: MetricOut | None = None
    latest_risk_score: float | None = None
    latest_risk_level: str | None = None
    anomaly_detected: bool | None = None


class ServiceHealth(BaseModel):
    service_id: int
    service_name: str
    status: str
    last_health_check: datetime | None
    is_stale: bool
    latest_metric: MetricOut | None
