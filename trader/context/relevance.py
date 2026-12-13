from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime

from .models import ContextItem

TIER_BASE = {1: 30, 2: 20, 3: 10}
CATEGORY_WEIGHT = {
    "earnings": 30, "regulacion": 25, "evento_corporativo": 25, "reporte_periodico": 20,
    "macro": 15, "analistas": 5, "competencia": 5, "producto": 5, "insiders": 0, "otros": 0,
}


def recency_bonus(age_hours: float) -> int:
    if age_hours < 1:
        return 30
    if age_hours < 6:
        return 20
    if age_hours < 24:
        return 10
    return 0


def score(item: ContextItem, now: datetime, main_symbol: str) -> int:
    """Puntaje 0-100. Combina confiabilidad de la fuente, tipo de evento y frescura."""
    age_h = max((now - item.published_at).total_seconds() / 3600, 0)
    total = TIER_BASE.get(item.tier, 0) + CATEGORY_WEIGHT.get(item.category, 0) + recency_bonus(age_h)
    if item.kind == "news" and re.search(rf"\b{re.escape(main_symbol)}\b", item.title, re.I):
        total += 10
    return min(total, 100)


def with_score(item: ContextItem, now: datetime, main_symbol: str) -> ContextItem:
    return replace(item, relevance=score(item, now, main_symbol))
