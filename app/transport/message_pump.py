from __future__ import annotations

import asyncio
from collections import deque
from typing import Any


class MessagePump:
    """Keep control messages in order while coalescing camera frames to the newest."""

    def __init__(self) -> None:
        self._controls: deque[dict[str, Any]] = deque()
        self._frame: dict[str, Any] | None = None
        self._ready = asyncio.Event()
        self._closed = False

    def put(self, message: dict[str, Any]) -> None:
        if message.get("type") == "frame":
            self._frame = message
        else:
            self._controls.append(message)
        self._ready.set()

    async def get(self) -> dict[str, Any] | None:
        while True:
            if self._controls:
                return self._controls.popleft()
            if self._frame is not None:
                frame = self._frame
                self._frame = None
                return frame
            if self._closed:
                return None
            self._ready.clear()
            await self._ready.wait()

    def close(self) -> None:
        self._closed = True
        self._ready.set()
