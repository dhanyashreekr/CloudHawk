from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class MetricIngest(BaseModel):
    service_name: str = Field(min_length=2, max_length=100)
    timestamp: datetime | None = None
    cpu_usage: float = Field(ge=0, le=100)
    memory_usage: float = Field(ge=0, le=100)
    network_in: float = Field(default=0, ge=0)
    network_out: float = Field(default=0, ge=0)
    disk_usage: float | None = Field(default=None, ge=0, le=100)
    response_time: float | None = Field(default=None, ge=0)
    error_rate: float = Field(default=0, ge=0, le=100)


class MetricOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    timestamp: datetime
    cpu_usage: float
    memory_usage: float
    network_in: float
    network_out: float
    disk_usage: float | None
    response_time: float | None
    error_rate: float


class IngestResult(BaseModel):
    metric: MetricOut
    service_status: str
