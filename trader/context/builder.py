from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .config import Cadence, Settings
from .models import AssetInfo, ContextCard, LiveState
from .relevance import with_score

NY = ZoneInfo("America/New_York")


def market_session(now: datetime) -> str:
    """Sesión de EE.UU. según el horario normal. No contempla feriados."""
    t = now.astimezone(NY)
    if t.weekday() >= 5:
        return "cerrado"
    minutes = t.hour * 60 + t.minute
    if 9 * 60 + 30 <= minutes < 16 * 60:
        return "abierto"
    if 4 * 60 <= minutes < 9 * 60 + 30:
        return "pre-mercado"
    if 16 * 60 <= minutes < 20 * 60:
        return "post-mercado"
    return "cerrado"


def build_card(store, state: LiveState, asset: AssetInfo, timeframe: str, now: datetime,
               settings: Settings, cadence: Cadence) -> ContextCard:
    sym = asset.symbol
    since = now - timedelta(hours=cadence.news_lookback_h)

    news = [with_score(i, now, sym) for i in store.recent(sym, "news", since, 60)]
    filings = [with_score(i, now, sym) for i in store.recent(sym, "filing", now - timedelta(days=30), 20)]

    pool = [i for i in news + filings if i.relevance >= settings.alert_threshold and i.published_at >= since]
    highlights = sorted(pool, key=lambda i: (-i.relevance, -i.published_at.timestamp()))[:3]

    events = store.upcoming(sym, ("earnings", "macro"), now - timedelta(hours=3), now + timedelta(days=30), 6)

    return ContextCard(
        asset=asset, timeframe=timeframe, generated_at=now, session=market_session(now),
        quote=state.quotes.get(sym),
        related=[state.quotes[r] for r in asset.related if r in state.quotes],
        events=events, headlines=news[:8], filings=filings[:5], highlights=highlights,
        health=dict(state.health), alert_threshold=settings.alert_threshold)
