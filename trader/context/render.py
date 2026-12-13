from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from .classify import LABELS
from .models import ContextCard, ContextItem, Quote

WIDTH = 78
TIER_NAME = {1: "oficial", 2: "agregador", 3: "medio"}


def humanize_age(delta: timedelta) -> str:
    s = max(int(delta.total_seconds()), 0)
    if s < 90:
        return "recién"
    if s < 3600:
        return f"hace {s // 60} min"
    if s < 86400:
        return f"hace {s // 3600} h"
    return f"hace {s // 86400} d"


def humanize_countdown(delta: timedelta) -> str:
    s = int(delta.total_seconds())
    if s < 0:
        return "ya ocurrió (" + humanize_age(-delta) + ")"
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    if d:
        return f"en {d} d {h} h"
    if h:
        return f"en {h} h {m} min"
    return f"en {m} min"


def _fmt_quote(q: Quote) -> str:
    chg = ""
    if q.change is not None and q.change_pct is not None:
        chg = f"  {q.change:+.2f} ({q.change_pct:+.2f}%)"
    return f"{q.symbol:<5} ${q.price:,.2f}{chg}"


def _rule(title: str) -> str:
    return f"── {title} " + "─" * max(WIDTH - len(title) - 4, 3)


def _news_line(i: ContextItem, now: datetime, threshold: int) -> str:
    star = "★" if i.relevance >= threshold else " "
    cat = LABELS.get(i.category, i.category)
    return (f" {star} {humanize_age(now - i.published_at):<10} [{cat}] {i.title}\n"
            f"      {i.source} · {TIER_NAME.get(i.tier, '?')}")


def render_text(card: ContextCard, tz_name: str = "America/Argentina/Buenos_Aires") -> str:
    tz = ZoneInfo(tz_name)
    now = card.generated_at
    L: list[str] = []
    L.append(f"{card.asset.symbol} — {card.asset.name} · temporalidad {card.timeframe} · "
             f"sesión EE.UU.: {card.session} · {now.astimezone(tz):%H:%M:%S}")

    L.append(_rule("PRECIO"))
    if card.quote:
        q = card.quote
        L.append(" " + _fmt_quote(q))
        extra = []
        if q.gap_pct is not None:
            extra.append(f"gap de apertura {q.gap_pct:+.2f}%")
        if q.low and q.high:
            extra.append(f"rango del día {q.low:,.2f}–{q.high:,.2f}")
        if q.ts:
            extra.append(f"dato {humanize_age(now - q.ts)}")
        if extra:
            L.append("   " + " · ".join(extra))
    else:
        L.append(" sin datos de precio")
    if card.related:
        L.append("   correlacionados: " + " · ".join(
            f"{r.symbol} {r.change_pct:+.2f}%" if r.change_pct is not None else f"{r.symbol} ${r.price:,.2f}"
            for r in card.related))

    if card.highlights:
        L.append(_rule("DESTACADO"))
        for i in card.highlights:
            L.append(_news_line(i, now, card.alert_threshold))

    L.append(_rule("PRÓXIMOS EVENTOS"))
    if card.events:
        for e in card.events:
            local = e.event_at.astimezone(tz)
            aprox = "~" if e.extra.get("aprox") else ""
            L.append(f"   {humanize_countdown(e.event_at - now):<22} {aprox}{local:%a %d/%m %H:%M}  {e.title}")
    else:
        L.append("   nada cargado para los próximos 30 días")

    L.append(_rule("TITULARES"))
    if card.headlines:
        for i in card.headlines:
            L.append(_news_line(i, now, card.alert_threshold))
    else:
        L.append("   sin noticias en la ventana")

    L.append(_rule("FILINGS SEC"))
    if card.filings:
        for i in card.filings:
            L.append(f"   {humanize_age(now - i.published_at):<10} {i.title}")
    else:
        L.append("   sin filings recientes")

    L.append(_rule("FUENTES"))
    parts = []
    for name, h in card.health.items():
        if h.disabled_reason:
            parts.append(f"{name} ○ ({h.disabled_reason})")
        elif h.ok is None:
            parts.append(f"{name} …")
        elif h.ok:
            parts.append(f"{name} ✓")
        else:
            parts.append(f"{name} ✗ ({h.last_error})")
    L.append("   " + " · ".join(parts))
    L.append("")
    L.append("Contexto informativo: no es una recomendación de compra ni de venta.")
    return "\n".join(L)
