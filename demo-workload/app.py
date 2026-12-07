"""CloudHawk demo workload: a small service that behaves like a steady application and lets
CloudHawk inject BOUNDED faults (CPU, memory, latency, unavailability, a gradual degradation ramp).

Safety: every fault has a hard cap and an expiry, the admin API needs a token, and nothing here
touches the host: load is only generated inside this container (which Compose also resource-limits).
Baselines (28 % CPU, ~35 % memory, ~80 ms latency, ~30 % scratch disk) are chosen to look like a
steady service and to match the synthetic "normal" data the ML models were trained on.
"""
import asyncio
import hmac
import os
import random
import threading
import time

import psutil
from fastapi import Depends, FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from pydantic import BaseModel, Field

NAME = os.getenv("SERVICE_NAME", "demo-workload")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "")
CPU_LIMIT = float(os.getenv("CPU_LIMIT_CORES", "0.5"))
MEM_LIMIT_MB = float(os.getenv("MEM_LIMIT_MB", "256"))
BASE_CPU, BASE_MEM_PCT, BASE_LAT_MS, BASE_ERR = 28.0, 35.0, 80.0, 0.3
MAX_CPU_LEVEL = float(os.getenv("MAX_CPU_LEVEL", "65"))          # extra % on top of baseline
MAX_MEM_MB = float(os.getenv("MAX_MEM_PRESSURE_MB", "110"))
MAX_LATENCY_MS = float(os.getenv("MAX_LATENCY_MS", "2500"))
MAX_DURATION = float(os.getenv("MAX_DURATION_SECONDS", "300"))
DISK_QUOTA_MB, DISK_FILE_MB = 64, 20
STARTED_AT = time.time()

app = FastAPI(title=f"CloudHawk demo workload ({NAME})")
_lock = threading.Lock()
sim = {"cpu": (0.0, 0.0), "mem": (0.0, 0.0), "lat": (0.0, 0.0), "hung": (False, 0.0),
       "ramp": None}                                            # (value, expires_at); ramp: dict
_chunks: list[bytearray] = []
_ballast: list[bytearray] = []
_state = {"cpu_pct": BASE_CPU, "net_in": 0.0, "net_out": 0.0, "lat_ema": BASE_LAT_MS}


# ---------------------------------------------------------------- effective simulation values
def _active(key: str):
    val, exp = sim[key]
    if exp and time.time() > exp:
        sim[key] = (False if key == "hung" else 0.0, 0.0)
        return sim[key][0]
    return val


def effective() -> dict:
    cpu, mem, lat, hung = _active("cpu"), _active("mem"), _active("lat"), _active("hung")
    err, ramp = 0.0, sim["ramp"]
    if ramp:
        t = time.time() - ramp["start"]
        p = min(1.0, t / ramp["duration"])
        cpu, mem = max(cpu, p * MAX_CPU_LEVEL), max(mem, p * MAX_MEM_MB)
        lat, err = max(lat, p * MAX_LATENCY_MS * 0.6), p * 12
        if p >= 1.0 and ramp["fail"]:
            hung = True
        if t > ramp["duration"] + 90:                           # hold the end state for 90 s, then clear
            sim["ramp"] = None
    return {"cpu": min(cpu, MAX_CPU_LEVEL), "mem": min(mem, MAX_MEM_MB), "lat": min(lat, MAX_LATENCY_MS),
            "err": err, "hung": bool(hung)}


# ---------------------------------------------------------------- background threads
def _burner():
    """Busy-loop so that process CPU is about (baseline + injected level) % of the container's CPU limit."""
    while True:
        e = effective()
        duty = min(1.0, (BASE_CPU + e["cpu"]) / 100.0) * CPU_LIMIT
        duty = min(duty, 1.0)
        end = time.perf_counter() + 0.1 * duty
        while time.perf_counter() < end:
            pass
        time.sleep(0.1 * (1 - duty))


def _sampler():
    proc = psutil.Process()
    last_t, last_cpu = time.time(), sum(proc.cpu_times()[:2])
    last_net = psutil.net_io_counters()
    while True:
        time.sleep(2)
        now, cpu_t, net = time.time(), sum(proc.cpu_times()[:2]), psutil.net_io_counters()
        dt = max(now - last_t, 1e-6)
        _state["cpu_pct"] = min(100.0, 100.0 * (cpu_t - last_cpu) / dt / CPU_LIMIT)
        _state["net_in"] = (net.bytes_recv - last_net.bytes_recv) / dt / 1024
        _state["net_out"] = (net.bytes_sent - last_net.bytes_sent) / dt / 1024
        last_t, last_cpu, last_net = now, cpu_t, net


def _memory_sync():
    """Keep resident memory at baseline + injected pressure (allocated in 8 MB chunks)."""
    while True:
        time.sleep(1)
        want = int(effective()["mem"] // 8)
        with _lock:
            while len(_chunks) < want:
                _chunks.append(bytearray(os.urandom(1024)) * (8 * 1024))
            while len(_chunks) > want:
                _chunks.pop()


@app.on_event("startup")
def _startup():
    rss_mb = psutil.Process().memory_info().rss / 1e6
    ballast_mb = max(0, BASE_MEM_PCT / 100 * MEM_LIMIT_MB - rss_mb)
    for _ in range(int(ballast_mb // 8)):
        _ballast.append(bytearray(os.urandom(1024)) * (8 * 1024))
    os.makedirs("/tmp/cloudhawk-data", exist_ok=True)
    with open("/tmp/cloudhawk-data/scratch.bin", "wb") as f:
        f.write(os.urandom(1024 * 1024) * DISK_FILE_MB)
    for fn in (_burner, _sampler, _memory_sync):
        threading.Thread(target=fn, daemon=True).start()


# ---------------------------------------------------------------- public endpoints
async def _serve(path: str) -> dict:
    e = effective()
    started = time.perf_counter()
    await asyncio.sleep((BASE_LAT_MS * random.uniform(0.85, 1.15) + e["lat"]) / 1000)
    if e["hung"]:
        raise HTTPException(503, "service unavailable (simulated failure)")
    ms = (time.perf_counter() - started) * 1000
    _state["lat_ema"] = 0.7 * _state["lat_ema"] + 0.3 * ms
    return {"status": "ok", "service": NAME, "path": path}


@app.get("/health")
async def health():
    return await _serve("health")


@app.get("/work")
async def work():
    return await _serve("work")


def _scratch_pct() -> float:
    try:
        return os.path.getsize("/tmp/cloudhawk-data/scratch.bin") / 1e6 / DISK_QUOTA_MB * 100
    except OSError:
        return 0.0


def snapshot() -> dict:
    e = effective()
    rss_mb = psutil.Process().memory_info().rss / 1e6
    return {
        "cpu_usage_percent": round(_state["cpu_pct"], 2),
        "memory_usage_percent": round(min(100.0, rss_mb / MEM_LIMIT_MB * 100), 2),
        "network_in_kbps": round(_state["net_in"], 2), "network_out_kbps": round(_state["net_out"], 2),
        "disk_usage_percent": round(_scratch_pct(), 2),
        "response_time_ms": round(_state["lat_ema"] + e["lat"], 1),
        "error_rate_percent": round(BASE_ERR * random.uniform(0.3, 1.7) + e["err"], 2),
        "available": 0 if e["hung"] else 1, "uptime_seconds": round(time.time() - STARTED_AT),
        "sim_cpu_level": round(e["cpu"], 1), "sim_memory_mb": round(e["mem"], 1),
        "sim_latency_ms": round(e["lat"], 1), "sim_hung": 1 if e["hung"] else 0,
    }


@app.get("/metrics")
def metrics():
    reg = CollectorRegistry()
    for k, v in snapshot().items():
        Gauge(f"cloudhawk_{k}", k.replace("_", " "), registry=reg).set(v)
    return Response(generate_latest(reg), media_type=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------- admin (token protected)
def admin(x_admin_token: str = Header(default="")):
    if not ADMIN_TOKEN or not hmac.compare_digest(x_admin_token, ADMIN_TOKEN):
        raise HTTPException(401, "invalid admin token")


class Cpu(BaseModel):
    level: float = Field(ge=0, le=100)
    duration: float = Field(default=60, gt=0)


class Mem(BaseModel):
    mb: float = Field(ge=0)
    duration: float = Field(default=60, gt=0)


class Lat(BaseModel):
    ms: float = Field(ge=0)
    duration: float = Field(default=60, gt=0)


class Fail(BaseModel):
    duration: float = Field(default=120, gt=0)


class Ramp(BaseModel):
    duration: float = Field(default=120, ge=20)
    end_in_failure: bool = False


def _until(d: float) -> float:
    return time.time() + min(d, MAX_DURATION)


@app.get("/admin/state", dependencies=[Depends(admin)])
def admin_state():
    return {**effective(), "ramp_active": sim["ramp"] is not None,
            "limits": {"cpu": MAX_CPU_LEVEL, "memory_mb": MAX_MEM_MB, "latency_ms": MAX_LATENCY_MS, "duration_s": MAX_DURATION}}


@app.post("/admin/cpu", dependencies=[Depends(admin)])
def admin_cpu(b: Cpu):
    sim["cpu"] = (min(b.level, MAX_CPU_LEVEL), _until(b.duration))
    return admin_state()


@app.post("/admin/memory", dependencies=[Depends(admin)])
def admin_mem(b: Mem):
    sim["mem"] = (min(b.mb, MAX_MEM_MB), _until(b.duration))
    return admin_state()


@app.post("/admin/latency", dependencies=[Depends(admin)])
def admin_lat(b: Lat):
    sim["lat"] = (min(b.ms, MAX_LATENCY_MS), _until(b.duration))
    return admin_state()


@app.post("/admin/fail", dependencies=[Depends(admin)])
def admin_fail(b: Fail):
    sim["hung"] = (True, _until(b.duration))
    return admin_state()


@app.post("/admin/ramp", dependencies=[Depends(admin)])
def admin_ramp(b: Ramp):
    sim["ramp"] = {"start": time.time(), "duration": min(b.duration, MAX_DURATION), "fail": b.end_in_failure}
    return admin_state()


@app.post("/admin/recover", dependencies=[Depends(admin)])
def admin_recover():
    """Restore normal operation: clear every injected fault."""
    for k in ("cpu", "mem", "lat"):
        sim[k] = (0.0, 0.0)
    sim["hung"], sim["ramp"] = (False, 0.0), None
    return admin_state()


@app.post("/admin/reduce", dependencies=[Depends(admin)])
def admin_reduce():
    """Non-disruptive mitigation: halve every injected fault (and cancel any ramp at its current level)."""
    e = effective()
    now_exp = time.time() + 60
    sim["cpu"], sim["mem"], sim["lat"] = (e["cpu"] / 2, now_exp), (e["mem"] / 2, now_exp), (e["lat"] / 2, now_exp)
    sim["ramp"] = None
    return admin_state()


@app.post("/admin/restart", dependencies=[Depends(admin)])
def admin_restart():
    """Restart the application process. The container restart policy brings it back clean."""
    threading.Timer(0.5, lambda: os._exit(1)).start()
    return {"restarting": True}
