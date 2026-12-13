from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..models import AssetInfo, ContextItem
from .base import ItemSource


class LocalMacroCalendar(ItemSource):
    """Calendario macro mantenido a mano en un JSON (v0).

    Formato: [{"name": "FOMC: decisión de tasas", "at": "AAAA-MM-DDTHH:MM:SS-05:00", "importance": "alta"}]
    Cargá las fechas desde fuentes oficiales (federalreserve.gov, bls.gov). La hora debe llevar zona horaria.
    Las entradas inválidas se saltean y quedan en `self.skipped`.
    """
    name = "calendario-local"
    tier = 1

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.skipped: list[str] = []

    async def fetch(self, asset: AssetInfo, now: datetime, lookback_h: int) -> list[ContextItem]:
        if not self.path.is_file():
            return []
        raw = await asyncio.to_thread(self.path.read_text, encoding="utf-8")
        data = json.loads(raw)  # un JSON roto es un error real: se reporta en la salud de la fuente
        self.skipped = []
        items: list[ContextItem] = []
        for e in data:
            try:
                at = datetime.fromisoformat(e["at"])
                if at.tzinfo is None:
                    raise ValueError("falta zona horaria")
                at = at.astimezone(timezone.utc)
                name = e["name"]
            except (KeyError, ValueError, TypeError) as err:
                self.skipped.append(f"{e!r}: {err}")
                continue
            items.append(ContextItem(
                id="macro:" + hashlib.sha1(f"{name}{at.isoformat()}".encode()).hexdigest()[:16],
                kind="macro", source=self.name, tier=self.tier, title=name, published_at=at, event_at=at,
                category="macro", extra={"importancia": e.get("importance", "")}))
        return items
