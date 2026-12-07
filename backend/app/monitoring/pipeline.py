"""Monitoring pipeline (Milestones 3-5): collect -> probe -> store -> predict -> incidents -> (optional) recovery.

Each tick it reads gauges from Prometheus (falling back to the workload's own /metrics if
Prometheus has nothing), probes /health, stores one metric row per reachable service and
updates the service status with the simple rule-based classifier. An unreachable service is
recorded as critical and never stops the loop. Each stored reading is scored by the ML engine, incident rules run on the result, and (only when
auto-healing is enabled) allowlisted recovery actions are planned.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.targets import Target, get_targets
from app.database.session import SessionLocal
from app.deps import deps
from app.monitoring import state
from app.schemas.metric import MetricIngest
from app.healing import engine as healing
from app.services import analysis, incidents, registry, runtime_settings
from app.websocket.manager import manager

log = logging.getLogger("cloudhawk.pipeline")
info: dict = {"last_tick": None, "ticks": 0, "last_error": None, "prometheus_ok": None}


def _clamp(v, lo=0.0, hi=100.0) -> float:
    return max(lo, min(hi, float(v)))


def store_target(target: Target, metrics: dict | None, source: str, probe_ok: bool, latency: float | None) -> str | None:
    """Persist one service's reading. Returns the service status after the update."""
    now = datetime.now(timezone.utc)
    st = state.get(target.name)
    st.source, st.last_tick = source, now
    with SessionLocal() as db:
        svc = registry.get_by_name(db, target.name)
        if svc is None:
            return None
        if metrics:
            rt = latency if latency is not None else metrics.get("response_time_ms")
            registry.record_metric(db, svc, MetricIngest(
                service_name=svc.service_name, timestamp=now,
                cpu_usage=_clamp(metrics.get("cpu_usage_percent", 0)),
                memory_usage=_clamp(metrics.get("memory_usage_percent", 0)),
                network_in=max(0.0, metrics.get("network_in_kbps", 0)),
                network_out=max(0.0, metrics.get("network_out_kbps", 0)),
                disk_usage=_clamp(metrics["disk_usage_percent"]) if "disk_usage_percent" in metrics else None,
                response_time=max(0.0, rt) if rt is not None else None,
                error_rate=_clamp(metrics.get("error_rate_percent", 0))))
            if "uptime_seconds" in metrics:
                svc.meta = {**(svc.meta or {}), "uptime_seconds": metrics["uptime_seconds"]}
        else:
            svc.last_health_check = now          # reachable or not, we did check
        if not probe_ok:
            svc.status = "critical"              # failed health check overrides the metric rules
        db.commit()
        return svc.status


def process_incidents(name: str, settings: dict) -> list[dict]:
    """Run the incident rules for one service. Returns the incident events (created / resolved)."""
    with SessionLocal() as db:
        svc = registry.get_by_name(db, name)
        if svc:
            st = state.get(name)
            return incidents.evaluate(db, svc, st, settings) + incidents.maybe_resolve(db, svc, st, settings)
    return []


def plan_healing(settings: dict) -> tuple[list[int], list[dict]]:
    with SessionLocal() as db:
        return healing.plan_auto_actions(db, settings)


def _r(v, digits: int = 1):
    return None if v is None else round(float(v), digits)


def service_update(target: Target, status: str | None, ok: bool, source: str, metrics: dict | None,
                   latency: float | None, pred: dict | None) -> dict:
    """Compact per-service snapshot carried by the `tick` WebSocket event."""
    m = metrics or {}
    rt = latency if latency is not None else m.get("response_time_ms")
    return {"service": target.name, "status": status, "reachable": ok, "source": source,
            "cpu": _r(m.get("cpu_usage_percent")), "memory": _r(m.get("memory_usage_percent")),
            "response_ms": _r(rt), "network_in": _r(m.get("network_in_kbps")), "network_out": _r(m.get("network_out_kbps")),
            "error_rate": _r(m.get("error_rate_percent"), 2),
            "risk_score": pred["risk_score"] if pred else None, "risk_level": pred["risk_level"] if pred else None,
            "anomaly": pred["anomaly_detected"] if pred else None}


def load_settings() -> dict:
    with SessionLocal() as db:
        return runtime_settings.load(db)


async def tick() -> None:
    targets = get_targets()
    settings = await asyncio.to_thread(load_settings)
    fetched = await deps.fetch_metrics(targets)
    probes = await asyncio.gather(*(deps.probe(t.url) for t in targets))
    updates: list[dict] = []
    for t, (ok, latency) in zip(targets, probes):
        state.record_probe(t.name, ok)
        source, metrics = fetched.get(t.name, ("none", None))
        status = await asyncio.to_thread(store_target, t, metrics, source, ok, latency)
        pred = None
        try:
            pred = await asyncio.to_thread(analysis.analyze_by_name, t.name)
        except Exception:  # noqa: BLE001 - a model problem must not stop collection
            log.exception("Prediction failed for %s", t.name)
        for ev in await asyncio.to_thread(process_incidents, t.name, settings):
            manager.publish(ev["type"], ev["data"])
        updates.append(service_update(t, status, ok, source, metrics, latency, pred))
    action_ids, heal_events = await asyncio.to_thread(plan_healing, settings)
    for ev in heal_events:
        manager.publish(ev["type"], ev["data"])
    for action_id in action_ids:
        healing.launch(action_id)
    info.update(last_tick=datetime.now(timezone.utc).isoformat(), ticks=info["ticks"] + 1,
                prometheus_ok=any(s == "prometheus" for s, _ in fetched.values()))
    manager.publish("tick", {"ticks": info["ticks"], "last_tick": info["last_tick"], "services": updates})


async def run_forever() -> None:
    interval = 10
    while True:
        started = asyncio.get_event_loop().time()
        try:
            await tick()
            info["last_error"] = None
        except Exception as exc:  # noqa: BLE001 - the monitor must never die
            info["last_error"] = f"{type(exc).__name__}: {exc}"
            log.exception("Monitoring tick failed")
        try:
            interval = (await asyncio.to_thread(load_settings))["collection_interval_seconds"]
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(max(1.0, interval - (asyncio.get_event_loop().time() - started)))
