from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from ..models import AssetInfo, ContextItem, Quote


class ItemSource(ABC):
    """Fuente que devuelve ítems de contexto (noticias, filings, calendario)."""
    name: str
    tier: int

    @abstractmethod
    async def fetch(self, asset: AssetInfo, now: datetime, lookback_h: int) -> list[ContextItem]: ...


class QuoteSource(ABC):
    name: str

    @abstractmethod
    async def get_quote(self, symbol: str) -> Quote: ...
