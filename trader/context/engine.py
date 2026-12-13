from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Awaitable, Callable

import httpx

from .builder import build_card, market_session
from .config import ASSETS, CADENCES, Settings
from .http import RateLimiter, SourceError
from .models import ContextCard, ContextItem, LiveState, SourceHealth, utcnow
from .relevance import score
from .sources.base import ItemSource
from .sources.edgar import EdgarFilings
from .sources.finnhub import FinnhubClient, FinnhubEarnings, FinnhubNews, FinnhubQuotes
from .sources.macro import LocalMacroCalendar
from .store import Store

log = logging.getLogger("contexto")


@dataclass
class Job:
    name: str
    interval: Callable[[], float]
    run: Callable[[], Awaitable[None]]
    is_quote: bool = False
    wake: asyncio.Event = field(default_factory=asyncio.Event)


class Engine:
    def __init__(self, settings: Settings, symbol: str, timeframe: str, *,
                 http: httpx.AsyncClient | None = None, clock: Callable[[], datetime] = utcnow):
        if symbol not in ASSETS:
            raise ValueError(f"Activo no soportado: {symbol}. Disponibles: {', '.join(ASSETS)}")
        if timeframe not in CADENCES:
            raise ValueError(f"Temporalidad no soportada: {timeframe}. Disponibles: {', '.join(CADENCES)}")
        self.settings, self.asset, self.timeframe = settings, ASSETS[symbol], timeframe
        self.cadence = CADENCES[timeframe]
        self.clock = clock
        self.store = Store(settings.db_path)
        self.state = LiveState()
        self.dirty = asyncio.Event()
        self._http = http
        self._owns_http = http is None
        self._warm: set[str] = set()  # jobs que ya corrieron una vez (para no alertar por el backlog inicial)
        self.jobs: list[Job] = []

    # ---------- ciclo de vida ----------
    async def __aenter__(self) -> "Engine":
        if self._http is None:
            self._http = httpx.AsyncClient(timeout=15.0, follow_redirects=True)
        self._setup()
        return self

    async def __aexit__(self, *exc) -> None:
        if self._owns_http and self._http is not None:
            await self._http.aclose()

    def _setup(self) -> None:
        s, c = self.settings, self.cadence
        health = self.state.health

        def slow_when_closed(base: int) -> Callable[[], float]:
            return lambda: base * (5 if market_session(self.clock()) == "cerrado" else 1)

        if s.finnhub_key:
            fh = FinnhubClient(s.finnhub_key, self._http, RateLimiter(s.finnhub_max_per_min))
            quotes = FinnhubQuotes(fh)
            self._add("finnhub-precio", slow_when_closed(c.quote_s),
                      lambda: self._quote_job(quotes, [self.asset.symbol]), is_quote=True)
            if self.asset.related:
                self._add("finnhub-correlacionados", slow_when_closed(c.related_quote_s),
                          lambda: self._quote_job(quotes, list(self.asset.related)), is_quote=True)
            self._add_items("finnhub-noticias", FinnhubNews(fh), c.news_s, c.news_lookback_h)
            self._add_items("finnhub-earnings", FinnhubEarnings(fh), c.calendar_s, 0)
        else:
            for n in ("finnhub-precio", "finnhub-noticias", "finnhub-earnings"):
                health[n] = SourceHealth(disabled_reason="falta FINNHUB_API_KEY")

        if s.sec_user_agent:
            self._add_items("sec-edgar", EdgarFilings(self._http, s.sec_user_agent), c.filings_s, 0)
        else:
            health["sec-edgar"] = SourceHealth(disabled_reason="falta SEC_USER_AGENT")

        self._add_items("calendario-local", LocalMacroCalendar(s.macro_file), c.calendar_s, 0)

    def _add(self, name: str, interval: Callable[[], float], run: Callable[[], Awaitable[None]],
             is_quote: bool = False) -> None:
        self.jobs.append(Job(name, interval, run, is_quote))
        self.state.health.setdefault(name, SourceHealth())

    def _add_items(self, name: str, src: ItemSource, interval_s: int, lookback_h: int) -> None:
        self._add(name, lambda: interval_s, lambda: self._items_job(name, src, lookback_h))

    # ---------- trabajos ----------
    async def _quote_job(self, source, symbols: list[str]) -> None:
        errors, ok = [], 0
        for sym in symbols:
            try:
                self.state.quotes[sym] = await source.get_quote(sym)
                ok += 1
            except SourceError as e:
                errors.append(f"{sym}: {e}")
        if errors and not ok:
            raise SourceError("; ".join(errors))

    async def _items_job(self, job_name: str, src: ItemSource, lookback_h: int) -> None:
        now = self.clock()
        items = await src.fetch(self.asset, now, lookback_h)
        alerts: list[ContextItem] = []
        for it in items:
            if it.kind in ("earnings", "macro"):
                self.store.upsert(self.asset.symbol, it, now)
            elif self.store.insert_if_new(self.asset.symbol, it, now):
                if score(it, now, self.asset.symbol) >= self.settings.alert_threshold:
                    alerts.append(it)
        if alerts and job_name in self._warm:
            log.info("alerta: %s", "; ".join(a.title for a in alerts))
            for j in self.jobs:          # un ítem de alta relevancia fuerza refresco de precios ya mismo
                if j.is_quote:
                    j.wake.set()
        self._warm.add(job_name)
        self.dirty.set()

    # ---------- ejecución ----------
    async def _run_job(self, job: Job) -> bool:
        h = self.state.health[job.name]
        try:
            await job.run()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # una fuente caída no debe tumbar al resto
            h.ok, h.last_error = False, str(e) or type(e).__name__
            log.warning("%s falló: %s", job.name, h.last_error)
            return False
        h.ok, h.last_ok, h.last_error = True, self.clock(), None
        return True

    async def _loop(self, job: Job, stop: asyncio.Event) -> None:
        failures = 0
        while not stop.is_set():
            if await self._run_job(job):
                failures, delay = 0, job.interval()
            else:
                failures += 1
                delay = max(job.interval(), min(5 * 2 ** failures, 300))  # backoff: 10, 20, 40 … 300 s
            self.dirty.set()
            job.wake.clear()
            waiters = {asyncio.create_task(stop.wait()), asyncio.create_task(job.wake.wait())}
            _, pending = await asyncio.wait(waiters, timeout=delay, return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()

    async def refresh_once(self) -> None:
        """Corre cada fuente una sola vez (para --once y pruebas)."""
        for job in self.jobs:
            await self._run_job(job)

    async def run(self, stop: asyncio.Event) -> None:
        tasks = [asyncio.create_task(self._loop(j, stop)) for j in self.jobs]
        await stop.wait()
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def card(self) -> ContextCard:
        return build_card(self.store, self.state, self.asset, self.timeframe, self.clock(),
                          self.settings, self.cadence)
