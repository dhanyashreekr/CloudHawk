from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import UTCDateTime, utcnow

SERVICE_STATUSES = ("healthy", "warning", "critical", "unknown")


class Service(Base):
    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("status IN ('healthy','warning','critical','unknown')", name="ck_services_status"),
        Index("ix_services_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_name: Mapped[str] = mapped_column(String(100), unique=True)
    container_id: Mapped[str | None] = mapped_column(String(100), unique=True)
    service_type: Mapped[str] = mapped_column(String(50), default="application")
    status: Mapped[str] = mapped_column(String(20), default="unknown")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    last_health_check: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # "metadata" is reserved by SQLAlchemy's declarative API, so the attribute is `meta`.
    meta: Mapped[dict] = mapped_column("metadata", JSON, default=dict)

    metrics = relationship("Metric", back_populates="service", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="service", cascade="all, delete-orphan")
    incidents = relationship("Incident", back_populates="service", cascade="all, delete-orphan")
    healing_actions = relationship("HealingAction", back_populates="service", cascade="all, delete-orphan")
