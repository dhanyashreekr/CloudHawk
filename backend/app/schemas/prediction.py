from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    service_id: int
    service_name: str | None = None
    timestamp: datetime
    risk_score: float
    risk_level: str
    anomaly_detected: bool
    predicted_failure: bool
    explanation: str | None
    contributing_features: dict | None
    model_version: str


class AnalyzeRequest(BaseModel):
    service_id: int = Field(ge=1)


class AnalyzeResult(BaseModel):
    service_id: int
    service_name: str
    timestamp: datetime
    risk_score: float
    risk_level: str
    anomaly_detected: bool
    anomaly_score: float
    predicted_failure: bool
    model_probability: float
    explanation: str
    contributing_features: list[dict]
    suggested_action: str
    model_version: str
    note: str = "Model estimate from synthetic training data. Not a guarantee. Not stored."
