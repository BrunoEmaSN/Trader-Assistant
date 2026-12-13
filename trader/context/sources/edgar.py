from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timedelta, timezone

import httpx

from ..classify import classify_filing
from ..http import SourceError, get_json
from ..models import AssetInfo, ContextItem
from .base import ItemSource

KEEP_FORMS = {"8-K", "10-Q", "10-K", "4"}
ITEM_LABELS = {
    "1.01": "acuerdo material", "1.05": "incidente de ciberseguridad", "2.02": "resultados financieros",
    "2.05": "costos de reestructuración", "5.02": "cambios en directivos", "5.07": "votación de accionistas",
    "7.01": "Reg FD", "8.01": "otros eventos", "9.01": "anexos",
}


class EdgarFilings(ItemSource):
    """Filings recientes del emisor en SEC EDGAR (fuente oficial, nivel 1)."""
    name = "sec-edgar"
    tier = 1
    MIN_GAP_S = 0.15  # EDGAR permite ~10 pedidos/s; vamos muy por debajo

    def __init__(self, http: httpx.AsyncClient, user_agent: str, lookback_days: int = 30):
        self.http, self.user_agent, self.lookback_days = http, user_agent, lookback_days

    async def fetch(self, asset: AssetInfo, now: datetime, lookback_h: int) -> list[ContextItem]:
        await asyncio.sleep(self.MIN_GAP_S)
        url = f"https://data.sec.gov/submissions/CIK{asset.cik:010d}.json"
        data = await get_json(self.http, url, headers={"User-Agent": self.user_agent})
        try:
            recent = data["filings"]["recent"]
            rows = zip(recent["accessionNumber"], recent["filingDate"], recent["form"],
                       recent["primaryDocument"], recent.get("acceptanceDateTime", []) or [None] * len(recent["form"]),
                       recent.get("items", []) or [""] * len(recent["form"]),
                       recent.get("primaryDocDescription", []) or [""] * len(recent["form"]))
        except (KeyError, TypeError) as e:
            raise SourceError("formato inesperado en EDGAR") from e

        cutoff = now - timedelta(days=self.lookback_days)
        items: list[ContextItem] = []
        for acc, fdate, form, doc, accepted, item_codes, desc in rows:
            if form not in KEEP_FORMS:
                continue
            published = _parse_dt(accepted, fdate)
            if published < cutoff:
                continue
            title = _title(form, item_codes, desc)
            link = f"https://www.sec.gov/Archives/edgar/data/{asset.cik}/{acc.replace('-', '')}/{doc}"
            items.append(ContextItem(
                id="edgar:" + hashlib.sha1(acc.encode()).hexdigest()[:16], kind="filing",
                source=self.name, tier=self.tier, title=title, url=link, published_at=published,
                tickers=(asset.symbol,), category=classify_filing(form, item_codes),
                extra={"form": form, "accession": acc, "items": item_codes}))
        return items


def _parse_dt(accepted: str | None, filing_date: str) -> datetime:
    if accepted:
        try:
            return datetime.fromisoformat(accepted.replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            pass
    return datetime.fromisoformat(filing_date).replace(tzinfo=timezone.utc)


def _title(form: str, item_codes: str, desc: str) -> str:
    if form == "4":
        return "Form 4: operación de un insider"
    if form == "8-K" and item_codes:
        labels = [ITEM_LABELS.get(c.strip(), f"ítem {c.strip()}") for c in item_codes.split(",") if c.strip()]
        return "8-K: " + "; ".join(labels)
    return f"{form}: {desc}" if desc else form
