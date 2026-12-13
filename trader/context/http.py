from __future__ import annotations

import asyncio
import time
from collections import deque
from typing import Any, Awaitable, Callable

import httpx


class SourceError(Exception):
    """Falla de una fuente de datos (red, credenciales, formato, límites)."""


class RateLimiter:
    """Ventana deslizante: como máximo `max_calls` pedidos cada `period` segundos."""

    def __init__(self, max_calls: int, period: float = 60.0,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self.max_calls, self.period = max_calls, period
        self._clock, self._sleep = clock, sleep
        self._calls: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._clock()
                while self._calls and now - self._calls[0] >= self.period:
                    self._calls.popleft()
                if len(self._calls) < self.max_calls:
                    self._calls.append(now)
                    return
                await self._sleep(self.period - (now - self._calls[0]) + 0.01)


async def get_json(client: httpx.AsyncClient, url: str, *, params: dict | None = None,
                   headers: dict | None = None) -> Any:
    try:
        r = await client.get(url, params=params, headers=headers)
    except httpx.HTTPError as e:
        raise SourceError(f"red: {type(e).__name__}") from e
    if r.status_code == 429:
        raise SourceError("límite de pedidos alcanzado (429)")
    if r.status_code in (401, 403):
        raise SourceError(f"acceso denegado ({r.status_code}): revisá la clave o el plan")
    if r.status_code >= 400:
        raise SourceError(f"HTTP {r.status_code}")
    try:
        return r.json()
    except ValueError as e:
        raise SourceError("la respuesta no es JSON") from e
