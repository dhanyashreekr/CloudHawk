"""WebSocket connection manager (Milestone 7).

One process-wide ``manager`` keeps the set of connected dashboards and fans events out to them.

``publish()`` is safe to call from ANY thread (the collector, sync FastAPI routes and the healing
engine all run partly in worker threads). It does nothing when nobody is connected, so the
pipeline and the test-suite are unaffected when no dashboard is open.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
from datetime import datetime, timezone

from fastapi import WebSocket

log = logging.getLogger("cloudhawk.ws")

MAX_CONNECTIONS = 50        # a demo dashboard needs a handful; refuse floods
SEND_TIMEOUT = 2.0          # a client that cannot take a message in 2 s is dropped, never waited on


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConnectionManager:
    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._seq = itertools.count(1)

    @property
    def count(self) -> int:
        return len(self._clients)

    async def connect(self, ws: WebSocket) -> bool:
        """Accept the socket. Returns False (and closes it) when the server is full."""
        if len(self._clients) >= MAX_CONNECTIONS:
            await ws.close(code=1013)          # 1013 = try again later
            return False
        await ws.accept()
        self._loop = asyncio.get_running_loop()
        self._clients.add(ws)
        log.info("WebSocket client connected (%d total)", len(self._clients))
        return True

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self._clients:
            self._clients.discard(ws)
            log.info("WebSocket client disconnected (%d left)", len(self._clients))

    async def broadcast(self, event: dict) -> None:
        if not self._clients:
            return
        message = {"seq": next(self._seq), "ts": _now(), **event}
        dead: list[WebSocket] = []

        async def send(ws: WebSocket) -> None:
            try:
                await asyncio.wait_for(ws.send_json(message), SEND_TIMEOUT)
            except Exception:  # noqa: BLE001 - any failure means this client is gone or too slow
                dead.append(ws)

        await asyncio.gather(*(send(ws) for ws in list(self._clients)))
        for ws in dead:
            self.disconnect(ws)

    def publish(self, event_type: str, data: dict | None = None) -> None:
        """Fire-and-forget broadcast, callable from any thread or from the event loop itself."""
        loop = self._loop
        if loop is None or loop.is_closed() or not self._clients:
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast({"type": event_type, "data": data or {}}), loop)
        except RuntimeError:                   # loop shut down between the check and the call
            log.debug("publish(%s) skipped: event loop is closed", event_type)


manager = ConnectionManager()
