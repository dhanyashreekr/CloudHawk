from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import UTCDateTime, utcnow


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (
        Index("ix_incidents_service_status", "service_id", "status"),
        CheckConstraint("severity IN ('INFO','LOW','MEDIUM','HIGH','CRITICAL')", name="ck_incidents_severity"),
        CheckConstraint("status IN ('OPEN','INVESTIGATING','RESOLVED')", name="ck_incidents_status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    incident_type: Mapped[str] = mapped_column(String(50))
    severity: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolution: Mapped[str | None] = mapped_column(Text)

    service = relationship("Service", back_populates="incidents")
    healing_actions = relationship("HealingAction", back_populates="incident")


class HealingAction(Base):
    """Audit record of a recovery action. Filled from Milestone 5 onward."""

    __tablename__ = "healing_actions"
    __table_args__ = (
        Index("ix_healing_service_started", "service_id", "started_at"),
        CheckConstraint("action_status IN ('PENDING','RUNNING','SUCCESS','FAILED','REJECTED')", name="ck_healing_status"),
        CheckConstraint("execution_mode IN ('MANUAL','AUTOMATIC')", name="ck_healing_mode"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    incident_id: Mapped[int | None] = mapped_column(ForeignKey("incidents.id", ondelete="SET NULL"))
    action_type: Mapped[str] = mapped_column(String(50))
    action_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    reason: Mapped[str] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    result: Mapped[str | None] = mapped_column(Text)
    execution_mode: Mapped[str] = mapped_column(String(20), default="MANUAL")

    service = relationship("Service", back_populates="healing_actions")
    incident = relationship("Incident", back_populates="healing_actions")
