"""Calls the demo workload's token-protected admin API. Only ever called with allowlisted targets."""
import httpx

from app.core.config import get_settings
from app.core.targets import Target


async def admin_call(target: Target, path: str, body: dict | None = None, method: str = "POST") -> dict:
    token = get_settings().workload_admin_token
    if not token:
        raise RuntimeError("WORKLOAD_ADMIN_TOKEN is not configured")
    async with httpx.AsyncClient(timeout=8) as c:
        r = await c.request(method, target.url + path, json=body, headers={"X-Admin-Token": token})
        r.raise_for_status()
        return r.json()
