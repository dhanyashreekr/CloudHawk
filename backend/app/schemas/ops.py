from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IncidentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    service_name: str | None = None
    incident_type: str
    severity: str
    description: str
    status: str
    created_at: datetime
    resolved_at: datetime | None
    resolution: str | None


Severity = Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]


class IncidentCreate(BaseModel):
    service_id: int
    incident_type: str = Field(default="MANUAL", min_length=2, max_length=50)
    severity: Severity
    description: str = Field(min_length=3, max_length=1000)


class IncidentPatch(BaseModel):
    status: Literal["OPEN", "INVESTIGATING", "RESOLVED"] | None = None
    severity: Severity | None = None
    description: str | None = Field(default=None, min_length=3, max_length=1000)
    resolution: str | None = Field(default=None, max_length=1000)


class HealingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    service_name: str | None = None
    incident_id: int | None
    action_type: str
    action_status: str
    reason: str
    started_at: datetime
    completed_at: datetime | None
    duration_seconds: float | None = None
    result: str | None
    execution_mode: str


class TriggerRequest(BaseModel):
    service_id: int
    action_type: str
    confirm: bool = False
    reason: str = Field(default="Manual recovery requested from the dashboard", max_length=300)


class ConfirmRequest(BaseModel):
    confirm: bool = False


class KillSwitchRequest(BaseModel):
    engaged: bool
