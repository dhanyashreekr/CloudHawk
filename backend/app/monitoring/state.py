"""In-memory probe state per service (resets when the backend restarts)."""
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime


WINDOW = 12   # recent probe results kept per service


@dataclass
class ServiceState:
    consecutive_failures: int = 0
    healthy_ticks: int = 0
    recent: deque = field(default_factory=lambda: deque(maxlen=WINDOW))   # True = probe ok
    window_start: datetime | None = None      # ignore older metrics after a verified recovery
    source: str = "none"
    last_tick: datetime | None = None


STATE: dict[str, ServiceState] = {}


def get(name: str) -> ServiceState:
    return STATE.setdefault(name, ServiceState())


def record_probe(name: str, ok: bool) -> ServiceState:
    s = get(name)
    s.recent.append(ok)
    s.consecutive_failures = 0 if ok else s.consecutive_failures + 1
    s.healthy_ticks = s.healthy_ticks + 1 if ok else 0
    return s


def recent_failures(name: str) -> int:
    return sum(1 for ok in get(name).recent if not ok)


def reset_after_recovery(name: str, now: datetime) -> None:
    s = get(name)
    s.consecutive_failures = 0
    s.recent.clear()
    s.window_start = now


def clear_all() -> None:
    STATE.clear()
