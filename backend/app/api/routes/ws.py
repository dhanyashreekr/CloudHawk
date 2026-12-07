"""Live-update WebSocket: GET /api/v1/ws (Milestone 7).

Server -> client only. The dashboard still loads its data from the REST API; events tell it WHAT
changed so it can refresh immediately instead of waiting for the next poll.

Messages are JSON: {"seq": int, "ts": iso8601, "type": str, "data": {...}}.
Types: hello, ping, pong, tick, incident_created, incident_resolved, healing_action,
       healing_status, settings_updated.

Security: browsers do not apply CORS to WebSockets, so the Origin header is checked against the
same allowlist as CORS (CORS_ORIGINS). Connections are capped and slow clients are dropped.
"""
import asyncio
import logging

from fastapi import APIRouter, WebSocket

from app.core.config import get_settings
from app.websocket.manager import _now, manager

router = APIRouter(tags=["live"])
log = logging.getLogger("cloudhawk.ws")
HEARTBEAT_SECONDS = 25      # server pings when idle; keeps proxies from closing a quiet connection


@router.websocket("/ws")
async def live(ws: WebSocket) -> None:
    settings = get_settings()
    origin = ws.headers.get("origin")
    if origin and origin not in settings.cors_origin_list:
        log.warning("WebSocket refused: origin %s is not allowed", origin)
        await ws.close(code=1008)              # 1008 = policy violation
        return
    if not await manager.connect(ws):
        return
    try:
        await ws.send_json({"seq": 0, "ts": _now(), "type": "hello",
                            "data": {"version": settings.app_version, "heartbeat_seconds": HEARTBEAT_SECONDS}})
        while True:
            try:
                text = await asyncio.wait_for(ws.receive_text(), timeout=HEARTBEAT_SECONDS)
                if text.strip().lower() == "ping":
                    await ws.send_json({"seq": 0, "ts": _now(), "type": "pong", "data": {}})
            except asyncio.TimeoutError:
                await ws.send_json({"seq": 0, "ts": _now(), "type": "ping", "data": {}})
    except Exception:  # noqa: BLE001 - disconnects and protocol errors both just end this session
        pass
    finally:
        manager.disconnect(ws)
