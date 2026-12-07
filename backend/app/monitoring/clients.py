"""Network clients for the monitoring pipeline. Every call is time-limited and never raises."""
import logging

import httpx

from app.core.config import get_settings
from app.core.targets import Target

log = logging.getLogger("cloudhawk.monitor")
PREFIX = "cloudhawk_"


def _strip(name: str) -> str:
    return name[len(PREFIX):] if name.startswith(PREFIX) else name


async def fetch_prometheus() -> dict[str, dict[str, float]] | None:
    """Instant query for every cloudhawk_* series. Returns {service_label: {metric: value}} or None."""
    url = get_settings().prometheus_url.rstrip("/") + "/api/v1/query"
    try:
        async with httpx.AsyncClient(timeout=4) as c:
            r = await c.get(url, params={"query": '{__name__=~"cloudhawk_.*",service!=""}'})
            r.raise_for_status()
            out: dict[str, dict[str, float]] = {}
            for item in r.json()["data"]["result"]:
                m = item["metric"]
                out.setdefault(m["service"], {})[_strip(m["__name__"])] = float(item["value"][1])
            return out
    except Exception as exc:  # noqa: BLE001
        log.debug("Prometheus query failed: %s", exc)
        return None


def parse_text(text: str) -> dict[str, float]:
    """Parse Prometheus text exposition (unlabelled gauges only, which is all the workload emits)."""
    out = {}
    for line in text.splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) == 2 and parts[0].startswith(PREFIX):
            try:
                out[_strip(parts[0])] = float(parts[1])
            except ValueError:
                pass
    return out


async def scrape_direct(target: Target) -> dict[str, float] | None:
    """Fallback when Prometheus has no fresh data: read the workload's /metrics endpoint directly."""
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(target.url + "/metrics")
            r.raise_for_status()
        return parse_text(r.text)
    except Exception as exc:  # noqa: BLE001
        log.debug("Direct scrape of %s failed: %s", target.name, exc)
        return None


async def fetch_metrics(targets: list[Target]) -> dict[str, tuple[str, dict[str, float]]]:
    """Prometheus first, direct scrape as fallback. Returns {name: (source, metrics)}."""
    prom = await fetch_prometheus() or {}
    out = {}
    for t in targets:
        if prom.get(t.name) and prom[t.name].get("cpu_usage_percent") is not None:
            out[t.name] = ("prometheus", prom[t.name])
        else:
            direct = await scrape_direct(t)
            if direct:
                out[t.name] = ("direct-scrape", direct)
    return out


async def probe(url: str) -> tuple[bool, float | None]:
    """Health check: GET <url>/health. Returns (ok, latency_ms)."""
    import time
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=3) as c:
            r = await c.get(url.rstrip("/") + "/health")
        return r.status_code == 200, (time.perf_counter() - started) * 1000
    except Exception:  # noqa: BLE001
        return False, None
