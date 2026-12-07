"""The allowlist of services CloudHawk may monitor AND act on. Nothing outside this list is ever touched."""
from dataclasses import dataclass

from app.core.config import get_settings


@dataclass(frozen=True)
class Target:
    name: str
    container: str
    url: str


DEFAULTS = "demo-workload|cloudhawk-demo-workload|http://demo-workload:8080,demo-api|cloudhawk-demo-api|http://demo-api:8080"


def get_targets() -> list[Target]:
    raw = get_settings().monitored_targets.strip() or DEFAULTS
    out = []
    for item in raw.split(","):
        parts = [p.strip() for p in item.split("|")]
        if len(parts) == 3 and all(parts):
            out.append(Target(*parts))
    return out


def target_for(name: str) -> Target | None:
    return next((t for t in get_targets() if t.name == name), None)
