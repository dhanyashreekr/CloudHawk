from pydantic import BaseModel, Field


class CpuLoad(BaseModel):
    service_id: int
    level: float = Field(ge=0, le=100)
    duration: float = Field(default=60, gt=0, le=300)


class MemoryLoad(BaseModel):
    service_id: int
    mb: float = Field(ge=0, le=500)
    duration: float = Field(default=60, gt=0, le=300)


class Latency(BaseModel):
    service_id: int
    ms: float = Field(ge=0, le=10000)
    duration: float = Field(default=60, gt=0, le=300)


class Failure(BaseModel):
    service_id: int
    duration: float = Field(default=120, gt=0, le=300)


class Recovery(BaseModel):
    service_id: int


class Degrade(BaseModel):
    service_id: int
    duration: float = Field(default=120, ge=20, le=300)
    end_in_failure: bool = False
