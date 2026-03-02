"""
Manage active websocket clients and broadcast messages.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any, Set

from fastapi import WebSocket


class WebSocketManager:
    def __init__(self):
        self._connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, event_type: str, data: Any) -> None:
        async with self._lock:
            if not self._connections:
                return

            message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False, default=str)
            dead_connections = set()
            for websocket in self._connections:
                try:
                    await websocket.send_text(message)
                except Exception:
                    dead_connections.add(websocket)

            self._connections -= dead_connections

    async def send_to(self, websocket: WebSocket, event_type: str, data: Any) -> None:
        try:
            message = json.dumps({"type": event_type, "data": data}, ensure_ascii=False, default=str)
            await websocket.send_text(message)
        except Exception:
            await self.disconnect(websocket)

    @property
    def connection_count(self) -> int:
        return len(self._connections)
