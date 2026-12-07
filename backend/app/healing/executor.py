"""Executes allowlisted recovery actions. The ONLY place that performs infrastructure side effects.

  reduce_load / restore_normal / restart_process -> the demo workload's token-protected admin API
  restart_container                              -> the isolated recovery agent (holds the Docker socket)

The API container never mounts the Docker socket and never sends arbitrary commands.
"""
import logging

import httpx

from app.core.config import get_settings
from app.core.targets import Target
from app.monitoring import workload_admin

log = logging.getLogger("cloudhawk.audit")

# action -> (disruptive?, human description)
ACTIONS: dict[str, tuple[bool, str]] = {
    "reduce_load": (False, "Halve injected CPU, memory and latency load"),
    "restore_normal": (False, "Restore the simulated service to normal operation"),
    "restart_process": (True, "Restart the application process in the demo workload"),
    "restart_container": (True, "Restart the demo container (via the recovery agent)"),
}
ADMIN_PATH = {"reduce_load": "/admin/reduce", "restore_normal": "/admin/recover", "restart_process": "/admin/restart"}


class Executor:
    async def run(self, action: str, target: Target) -> tuple[bool, str]:
        if action not in ACTIONS:
            return False, f"action '{action}' is not allowed"
        try:
            if action == "restart_container":
                s = get_settings()
                if not s.recovery_agent_url or not s.recovery_agent_token:
                    return False, "recovery agent is not configured"
                async with httpx.AsyncClient(timeout=30) as c:
                    r = await c.post(s.recovery_agent_url.rstrip("/") + "/v1/actions",
                                     json={"action": "restart_container", "target": target.container},
                                     headers={"Authorization": f"Bearer {s.recovery_agent_token}"})
                if r.status_code != 200:
                    return False, f"recovery agent refused: HTTP {r.status_code} {r.text[:120]}"
                return True, r.json().get("detail", "restarted")
            await workload_admin.admin_call(target, ADMIN_PATH[action])
            return True, f"{action} accepted by {target.name}"
        except Exception as exc:  # noqa: BLE001
            log.warning("action %s on %s failed: %s", action, target.name, exc)
            return False, f"{type(exc).__name__}: {exc}"
