from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .models import ContextItem

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    symbol TEXT NOT NULL,
    id TEXT NOT NULL,
    kind TEXT NOT NULL,
    source TEXT NOT NULL,
    tier INTEGER NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    url TEXT,
    published_at TEXT NOT NULL,
    event_at TEXT,
    tickers TEXT,
    category TEXT,
    extra TEXT,
    ingested_at TEXT NOT NULL,
    PRIMARY KEY (symbol, id)
);
CREATE INDEX IF NOT EXISTS idx_items_kind_pub ON items (symbol, kind, published_at);
CREATE INDEX IF NOT EXISTS idx_items_event ON items (symbol, event_at);
"""


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def _parse(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


class Store:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    @staticmethod
    def _params(symbol: str, it: ContextItem, now: datetime) -> tuple:
        return (symbol, it.id, it.kind, it.source, it.tier, it.title, it.summary, it.url,
                _iso(it.published_at), _iso(it.event_at), json.dumps(list(it.tickers)),
                it.category, json.dumps(it.extra, default=str), _iso(now))

    _INSERT = ("(symbol,id,kind,source,tier,title,summary,url,published_at,event_at,"
               "tickers,category,extra,ingested_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)")

    def insert_if_new(self, symbol: str, item: ContextItem, now: datetime) -> bool:
        """Devuelve True si el ítem no existía (deduplicación por id)."""
        cur = self.db.execute("INSERT OR IGNORE INTO items " + self._INSERT, self._params(symbol, item, now))
        self.db.commit()
        return cur.rowcount > 0

    def upsert(self, symbol: str, item: ContextItem, now: datetime) -> None:
        """Para calendarios: la fecha o las estimaciones pueden cambiar."""
        self.db.execute("INSERT OR REPLACE INTO items " + self._INSERT, self._params(symbol, item, now))
        self.db.commit()

    def recent(self, symbol: str, kind: str, since: datetime, limit: int = 50) -> list[ContextItem]:
        rows = self.db.execute(
            "SELECT * FROM items WHERE symbol=? AND kind=? AND published_at>=? "
            "ORDER BY published_at DESC LIMIT ?", (symbol, kind, _iso(since), limit)).fetchall()
        return [self._row(r) for r in rows]

    def upcoming(self, symbol: str, kinds: Iterable[str], start: datetime, end: datetime,
                 limit: int = 10) -> list[ContextItem]:
        kinds = tuple(kinds)
        marks = ",".join("?" * len(kinds))
        rows = self.db.execute(
            f"SELECT * FROM items WHERE symbol=? AND kind IN ({marks}) AND event_at>=? AND event_at<=? "
            "ORDER BY event_at ASC LIMIT ?", (symbol, *kinds, _iso(start), _iso(end), limit)).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(r: sqlite3.Row) -> ContextItem:
        return ContextItem(
            id=r["id"], kind=r["kind"], source=r["source"], tier=r["tier"], title=r["title"],
            summary=r["summary"] or "", url=r["url"] or "", published_at=_parse(r["published_at"]),
            event_at=_parse(r["event_at"]), tickers=tuple(json.loads(r["tickers"] or "[]")),
            category=r["category"] or "otros", extra=json.loads(r["extra"] or "{}"))
