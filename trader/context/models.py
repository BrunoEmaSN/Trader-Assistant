from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class AssetInfo:
    symbol: str
    name: str
    cik: int                      # identificador en SEC EDGAR
    related: tuple[str, ...] = ()  # activos correlacionados a mostrar


@dataclass
class Quote:
    symbol: str
    price: float
    change: float | None = None
    change_pct: float | None = None
    prev_close: float | None = None
    open: float | None = None
    high: float | None = None
    low: float | None = None
    ts: datetime | None = None

    @property
    def gap_pct(self) -> float | None:
        if self.open and self.prev_close:
            return (self.open / self.prev_close - 1) * 100
        return None


@dataclass
class ContextItem:
    id: str
    kind: str                     # news | filing | earnings | macro
    source: str
    tier: int                     # 1 oficial, 2 agregador por API, 3 medio vía RSS
    title: str
    published_at: datetime
    summary: str = ""
    url: str = ""
    event_at: datetime | None = None
    tickers: tuple[str, ...] = ()
    category: str = "otros"
    extra: dict = field(default_factory=dict)
    relevance: int = 0            # se calcula al armar la ficha (depende de la hora actual)


@dataclass
class SourceHealth:
    ok: bool | None = None        # None = todavía sin datos
    last_ok: datetime | None = None
    last_error: str | None = None
    disabled_reason: str | None = None


@dataclass
class LiveState:
    quotes: dict[str, Quote] = field(default_factory=dict)
    health: dict[str, SourceHealth] = field(default_factory=dict)


@dataclass
class ContextCard:
    asset: AssetInfo
    timeframe: str
    generated_at: datetime
    session: str
    quote: Quote | None
    related: list[Quote]
    events: list[ContextItem]
    headlines: list[ContextItem]
    filings: list[ContextItem]
    highlights: list[ContextItem]
    health: dict[str, SourceHealth]
    alert_threshold: int
