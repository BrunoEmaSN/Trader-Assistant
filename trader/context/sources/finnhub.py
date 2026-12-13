from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from ..classify import classify_text
from ..http import RateLimiter, SourceError, get_json
from ..models import AssetInfo, ContextItem, Quote
from .base import ItemSource, QuoteSource

NY = ZoneInfo("America/New_York")


class FinnhubClient:
    BASE = "https://finnhub.io/api/v1"

    def __init__(self, key: str, http: httpx.AsyncClient, limiter: RateLimiter):
        self.key, self.http, self.limiter = key, http, limiter

    async def get(self, path: str, **params):
        await self.limiter.acquire()
        return await get_json(self.http, self.BASE + path, params=params,
                              headers={"X-Finnhub-Token": self.key})


class FinnhubQuotes(QuoteSource):
    name = "finnhub-precio"

    def __init__(self, client: FinnhubClient):
        self.client = client

    async def get_quote(self, symbol: str) -> Quote:
        d = await self.client.get("/quote", symbol=symbol)
        if not isinstance(d, dict) or not d.get("c"):
            raise SourceError(f"sin cotización para {symbol}")
        ts = datetime.fromtimestamp(d["t"], tz=timezone.utc) if d.get("t") else None
        return Quote(symbol=symbol, price=float(d["c"]), change=d.get("d"), change_pct=d.get("dp"),
                     prev_close=d.get("pc") or None, open=d.get("o") or None,
                     high=d.get("h") or None, low=d.get("l") or None, ts=ts)


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


class FinnhubNews(ItemSource):
    name = "finnhub-noticias"
    tier = 2

    def __init__(self, client: FinnhubClient):
        self.client = client

    async def fetch(self, asset: AssetInfo, now: datetime, lookback_h: int) -> list[ContextItem]:
        since = now - timedelta(hours=lookback_h)
        data = await self.client.get("/company-news", symbol=asset.symbol,
                                     **{"from": since.date().isoformat(), "to": now.date().isoformat()})
        if not isinstance(data, list):
            raise SourceError("formato inesperado en noticias")
        items: list[ContextItem] = []
        for e in data:
            title = (e.get("headline") or "").strip()
            if not title or not e.get("datetime"):
                continue
            published = datetime.fromtimestamp(e["datetime"], tz=timezone.utc)
            if published < since:
                continue
            summary = (e.get("summary") or "").strip()[:300]
            tickers = tuple(t.strip() for t in (e.get("related") or "").split(",") if t.strip())
            items.append(ContextItem(
                # mismo titular sincronizado por varios medios = un solo ítem
                id="news:" + hashlib.sha1(_norm_title(title).encode()).hexdigest()[:16],
                kind="news", source=e.get("source") or "finnhub", tier=self.tier, title=title,
                summary=summary, url=e.get("url") or "", published_at=published, tickers=tickers,
                category=classify_text(title, summary)))
        return items


_HOUR_ET = {"bmo": (8, 0), "amc": (16, 5)}  # antes de apertura / después del cierre (aprox.)


class FinnhubEarnings(ItemSource):
    name = "finnhub-earnings"
    tier = 2

    def __init__(self, client: FinnhubClient):
        self.client = client

    async def fetch(self, asset: AssetInfo, now: datetime, lookback_h: int) -> list[ContextItem]:
        data = await self.client.get("/calendar/earnings", symbol=asset.symbol,
                                     **{"from": now.date().isoformat(),
                                        "to": (now + timedelta(days=90)).date().isoformat()})
        if not isinstance(data, dict):
            raise SourceError("formato inesperado en calendario de earnings")
        items: list[ContextItem] = []
        for e in data.get("earningsCalendar") or []:
            if not e.get("date"):
                continue
            h, m = _HOUR_ET.get(e.get("hour") or "", (12, 0))
            day = datetime.fromisoformat(e["date"])
            at = day.replace(hour=h, minute=m, tzinfo=NY).astimezone(timezone.utc)
            q, y = e.get("quarter"), e.get("year")
            items.append(ContextItem(
                id=f"earn:{asset.symbol}:{y}:{q}", kind="earnings", source=self.name, tier=self.tier,
                title=f"Resultados trimestrales {asset.symbol} (Q{q} {y})", published_at=at, event_at=at,
                tickers=(asset.symbol,), category="earnings",
                extra={"hora": e.get("hour"), "aprox": True, "eps_estimado": e.get("epsEstimate"),
                       "ingresos_estimados": e.get("revenueEstimate")}))
        return items
