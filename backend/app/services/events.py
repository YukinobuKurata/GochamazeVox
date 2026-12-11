"""Events for the screen (SSE, docs/ARCHITECTURE.md chapter 4). Publish from any thread."""
from __future__ import annotations

import asyncio
import threading
from typing import Any

_QUEUE_SIZE = 256


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]] = set()
        self._lock = threading.Lock()

    def subscribe(self) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]:
        sub = (asyncio.get_running_loop(), asyncio.Queue(maxsize=_QUEUE_SIZE))
        with self._lock:
            self._subscribers.add(sub)
        return sub

    def unsubscribe(self, sub: tuple[asyncio.AbstractEventLoop, asyncio.Queue[dict[str, Any]]]) -> None:
        with self._lock:
            self._subscribers.discard(sub)

    def publish(self, event: dict[str, Any]) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
        for loop, queue in subscribers:
            try:
                loop.call_soon_threadsafe(_put_latest, queue, event)
            except RuntimeError:  # the loop is closed
                self.unsubscribe((loop, queue))


def _put_latest(queue: asyncio.Queue[dict[str, Any]], event: dict[str, Any]) -> None:
    if queue.full():  # a slow screen loses the oldest events, never blocks generation
        queue.get_nowait()
    queue.put_nowait(event)
