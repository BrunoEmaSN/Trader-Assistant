from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from .models import AssetInfo

ASSETS: dict[str, AssetInfo] = {
    "NVDA": AssetInfo("NVDA", "NVIDIA", 1045605, ("AMD", "SMH", "QQQ")),
}


@dataclass(frozen=True)
class Cadence:
    """Cada cuántos segundos se refresca cada capa, según la temporalidad."""
    quote_s: int
    related_quote_s: int
    news_s: int
    filings_s: int
    calendar_s: int
    news_lookback_h: int


CADENCES: dict[str, Cadence] = {
    "1m":  Cadence(10, 60, 120, 120, 1800, 6),
    "5m":  Cadence(15, 60, 180, 180, 1800, 12),
    "15m": Cadence(30, 90, 300, 300, 3600, 24),
    "1h":  Cadence(60, 180, 600, 600, 3600, 48),
    "1d":  Cadence(300, 300, 1800, 1800, 7200, 168),
}


@dataclass(frozen=True)
class Settings:
    finnhub_key: str = ""
    sec_user_agent: str = ""
    db_path: Path = Path("data/contexto.db")
    macro_file: Path = Path("data/macro_events.json")
    finnhub_max_per_min: int = 30
    alert_threshold: int = 70
    display_tz: str = "America/Argentina/Buenos_Aires"

    @classmethod
    def from_env(cls, env_file: str = ".env") -> "Settings":
        load_env_file(env_file)
        return cls(
            finnhub_key=os.environ.get("FINNHUB_API_KEY", "").strip(),
            sec_user_agent=os.environ.get("SEC_USER_AGENT", "").strip(),
            finnhub_max_per_min=int(os.environ.get("FINNHUB_MAX_PER_MIN", "30")),
            display_tz=os.environ.get("DISPLAY_TZ", cls.display_tz),
        )


def load_env_file(path: str) -> None:
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
