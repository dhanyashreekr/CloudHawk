"""CloudHawk recovery agent: the ONLY component that can talk to the Docker daemon.

Why it exists: the API container must never receive the Docker socket (that would be root-level
control of the host). Instead this small agent holds the socket and exposes exactly one capability:

    POST /v1/actions  {"action": "restart_container", "target": "<allowlisted container name>"}

Guards (all enforced here, independent of the API):
  - bearer token (constant-time compare); no token configured -> every request is refused
  - action must be in ALLOWED_ACTIONS (only restart_container)
  - target must be in the ALLOWED_TARGETS env list AND carry the label cloudhawk.managed=true
  - no arbitrary commands, images, volumes or container creation
  - it is attached only to the internal Compose network and publishes no host port
"""
import hmac
import logging
import os
import time

import docker
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

log = logging.getLogger("recovery-agent")
logging.basicConfig(level=logging.INFO)

ALLOWED_ACTIONS = {"restart_container"}
MANAGED_LABEL = "cloudhawk.managed"
app = FastAPI(title="CloudHawk recovery agent")


def allowed_targets() -> set[str]:
    return {t.strip() for t in os.getenv("ALLOWED_TARGETS", "").split(",") if t.strip()}


def get_client():
    return docker.from_env()


def auth(authorization: str = Header(default="")):
    token = os.getenv("AGENT_TOKEN", "")
    given = authorization.removeprefix("Bearer ").strip()
    if not token or not hmac.compare_digest(given, token):
        raise HTTPException(401, "unauthorized")


class ActionRequest(BaseModel):
    action: str
    target: str


@app.get("/healthz")
def healthz():
    return {"status": "ok", "allowed_targets": sorted(allowed_targets())}


@app.post("/v1/actions", dependencies=[Depends(auth)])
def run_action(req: ActionRequest):
    if req.action not in ALLOWED_ACTIONS:
        log.warning("REFUSED action=%s target=%s (action not allowed)", req.action, req.target)
        raise HTTPException(403, f"action '{req.action}' is not allowed")
    if req.target not in allowed_targets():
        log.warning("REFUSED action=%s target=%s (target not allowlisted)", req.action, req.target)
        raise HTTPException(403, f"target '{req.target}' is not allowlisted")
    client = get_client()
    try:
        container = client.containers.get(req.target)
    except docker.errors.NotFound:
        raise HTTPException(404, "container not found")
    if container.labels.get(MANAGED_LABEL) != "true":
        log.warning("REFUSED action=%s target=%s (missing %s label)", req.action, req.target, MANAGED_LABEL)
        raise HTTPException(403, "container is not labelled as CloudHawk-managed")
    started = time.time()
    log.info("EXECUTING action=%s target=%s", req.action, req.target)
    container.restart(timeout=10)
    ms = int((time.time() - started) * 1000)
    log.info("DONE action=%s target=%s duration_ms=%d", req.action, req.target, ms)
    return {"ok": True, "detail": f"restarted {req.target}", "duration_ms": ms}
