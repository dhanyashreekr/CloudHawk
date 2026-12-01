from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, Float, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import UTCDateTime, utcnow


class Prediction(Base):
    """Model output. Filled from Milestone 4 onward."""

    __tablename__ = "predictions"
    __table_args__ = (
        Index("ix_predictions_service_time", "service_id", "timestamp"),
        CheckConstraint("risk_score BETWEEN 0 AND 100", name="ck_predictions_risk"),
        CheckConstraint("risk_level IN ('LOW','MODERATE','HIGH','CRITICAL')", name="ck_predictions_level"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    risk_score: Mapped[float] = mapped_column(Float)
    risk_level: Mapped[str] = mapped_column(String(20))
    anomaly_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    predicted_failure: Mapped[bool] = mapped_column(Boolean, default=False)
    explanation: Mapped[str | None] = mapped_column(Text)
    contributing_features: Mapped[dict | None] = mapped_column(JSON)
    model_version: Mapped[str] = mapped_column(String(50))

    service = relationship("Service", back_populates="predictions")
