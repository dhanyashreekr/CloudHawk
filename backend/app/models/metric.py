from datetime import datetime

from sqlalchemy import CheckConstraint, Float, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.database.types import UTCDateTime, utcnow


class Metric(Base):
    __tablename__ = "metrics"
    __table_args__ = (
        Index("ix_metrics_service_time", "service_id", "timestamp"),
        CheckConstraint("cpu_usage BETWEEN 0 AND 100", name="ck_metrics_cpu"),
        CheckConstraint("memory_usage BETWEEN 0 AND 100", name="ck_metrics_memory"),
        CheckConstraint("disk_usage IS NULL OR disk_usage BETWEEN 0 AND 100", name="ck_metrics_disk"),
        CheckConstraint("error_rate BETWEEN 0 AND 100", name="ck_metrics_error_rate"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("services.id", ondelete="CASCADE"))
    timestamp: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    cpu_usage: Mapped[float] = mapped_column(Float)          # percent
    memory_usage: Mapped[float] = mapped_column(Float)       # percent
    network_in: Mapped[float] = mapped_column(Float, default=0)   # KB/s
    network_out: Mapped[float] = mapped_column(Float, default=0)  # KB/s
    disk_usage: Mapped[float | None] = mapped_column(Float)  # percent
    response_time: Mapped[float | None] = mapped_column(Float)    # ms
    error_rate: Mapped[float] = mapped_column(Float, default=0)   # percent

    service = relationship("Service", back_populates="metrics")
