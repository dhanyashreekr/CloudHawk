"""Persistent runtime settings (stored in the system_settings table)."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.policy import Thresholds
from app.models import SystemSetting

DEFAULTS: dict = {
    "auto_healing_enabled": False,        # OFF by default; enable via POST /healing/enable
    "kill_switch": False,                 # when engaged, NO recovery action runs (manual or automatic)
    "safe_mode": True,                    # automatic mode may only run non-disruptive actions
    "recovery_cooldown_seconds": 60,
    "max_recovery_attempts": 3,           # per service within a 30 minute window
    "observation_window": 3,              # consecutive samples a condition must persist
    "risk_threshold": 80,                 # risk score that can trigger recovery
    "risk_moderate": 30, "risk_high": 60, "risk_critical": 80,
    "anomaly_threshold": None,            # None -> use the model's trained threshold
    "action_timeout_seconds": 30,
    "collection_interval_seconds": 10,
    "notifications_enabled": True,
    "notify_min_severity": "HIGH",
}
PROTECTED = {"auto_healing_enabled", "kill_switch"}   # changed only through dedicated /healing endpoints


class SettingsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    safe_mode: bool | None = None
    recovery_cooldown_seconds: int | None = Field(default=None, ge=5, le=3600)
    max_recovery_attempts: int | None = Field(default=None, ge=1, le=10)
    observation_window: int | None = Field(default=None, ge=1, le=20)
    risk_threshold: float | None = Field(default=None, ge=1, le=100)
    risk_moderate: float | None = Field(default=None, ge=1, le=99)
    risk_high: float | None = Field(default=None, ge=1, le=99)
    risk_critical: float | None = Field(default=None, ge=1, le=100)
    anomaly_threshold: float | None = Field(default=None, ge=0, le=2)
    action_timeout_seconds: int | None = Field(default=None, ge=5, le=120)
    collection_interval_seconds: int | None = Field(default=None, ge=2, le=300)
    notifications_enabled: bool | None = None
    notify_min_severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None

    @model_validator(mode="after")
    def _ordered(self):
        m, h, c = self.risk_moderate, self.risk_high, self.risk_critical
        if None not in (m, h) and m >= h:
            raise ValueError("risk_moderate must be lower than risk_high")
        if None not in (h, c) and h >= c:
            raise ValueError("risk_high must be lower than risk_critical")
        return self


def load(db: Session) -> dict:
    values = dict(DEFAULTS)
    values["collection_interval_seconds"] = get_settings().collection_interval_seconds   # env value is the default
    for row in db.scalars(select(SystemSetting)):
        if row.setting_name in DEFAULTS:
            values[row.setting_name] = row.setting_value
    return values


def save(db: Session, changes: dict) -> dict:
    for name, value in changes.items():
        if name not in DEFAULTS:
            raise KeyError(name)
        row = db.scalars(select(SystemSetting).where(SystemSetting.setting_name == name)).first()
        if row:
            row.setting_value = value
        else:
            db.add(SystemSetting(setting_name=name, setting_value=value))
    db.commit()
    return load(db)


def update(db: Session, patch: SettingsPatch) -> dict:
    changes = {k: v for k, v in patch.model_dump(exclude_unset=True).items()}
    merged = {**load(db), **changes}
    if not merged["risk_moderate"] < merged["risk_high"] < merged["risk_critical"]:
        raise ValueError("risk cut-offs must satisfy moderate < high < critical")
    return save(db, changes)


def thresholds(s: dict) -> Thresholds:
    return Thresholds(s["risk_moderate"], s["risk_high"], s["risk_critical"])
