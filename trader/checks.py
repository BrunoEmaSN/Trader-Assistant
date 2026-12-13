from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from .config import TraderConfig
from .context.config import ASSETS
from .context.http import RateLimiter, SourceError
from .context.sources.edgar import EdgarFilings
from .context.sources.finnhub import FinnhubClient, FinnhubQuotes

SYMBOLS = {"ok": "✓", "warn": "!", "off": "○", "error": "✗"}


@dataclass
class CheckResult:
    name: str
    status: str   # ok | warn | off | error
    detail: str

    def line(self) -> str:
        return f"  {SYMBOLS[self.status]} {self.name}: {self.detail}"


def mask_secret(s: str) -> str:
    return "****" if len(s) <= 8 else f"{s[:4]}…{s[-2:]}"


def offline_checks(cfg: TraderConfig) -> list[CheckResult]:
    r: list[CheckResult] = []
    r.append(CheckResult("archivo de configuración", "ok" if cfg.config_path else "warn",
                         str(cfg.config_path) if cfg.config_path else "ninguno: se usan los valores por defecto"))
    if cfg.general.asset not in ASSETS:
        r.append(CheckResult("activo", "warn", f"{cfg.general.asset} no tiene contexto disponible "
                             f"(soportados: {', '.join(ASSETS)}); el backtest sí funciona con cualquier activo"))
    else:
        r.append(CheckResult("activo", "ok", f"{cfg.general.asset} · temporalidad {cfg.general.timeframe}"))

    if cfg.finnhub_api_key:
        r.append(CheckResult("Finnhub (precio, noticias, earnings)", "ok",
                             f"activa, clave {mask_secret(cfg.finnhub_api_key)}, "
                             f"tope {cfg.context.finnhub_max_per_min} pedidos/min"))
    else:
        r.append(CheckResult("Finnhub (precio, noticias, earnings)", "off", "deshabilitada: falta FINNHUB_API_KEY en .env"))
    if cfg.sec_user_agent:
        st = "ok" if "@" in cfg.sec_user_agent else "warn"
        extra = "" if st == "ok" else " (debería incluir un email de contacto: la SEC lo pide)"
        r.append(CheckResult("SEC EDGAR (filings)", st, f"activa, User-Agent «{cfg.sec_user_agent}»{extra}"))
    else:
        r.append(CheckResult("SEC EDGAR (filings)", "off", "deshabilitada: falta SEC_USER_AGENT en .env"))

    mf = cfg.context.macro_file
    if mf.is_file():
        try:
            n = len(json.loads(mf.read_text(encoding="utf-8")))
            r.append(CheckResult("calendario macro local", "ok", f"{mf} ({n} eventos)"))
        except (ValueError, OSError) as e:
            r.append(CheckResult("calendario macro local", "error", f"{mf} no es un JSON válido ({e})"))
    else:
        r.append(CheckResult("calendario macro local", "warn", f"no existe {mf}; sin eventos macro"))

    dp = cfg.data.path
    if dp.is_file():
        r.append(CheckResult("datos históricos (backtest)", "ok", f"{dp} ({dp.stat().st_size / 1024:.0f} KB)"))
    else:
        r.append(CheckResult("datos históricos (backtest)", "warn",
                             f"no existe {dp}: `trader backtest` no va a poder correr hasta que lo crees"))
    r.append(CheckResult("estrategia", "ok", f"{cfg.strategy.name} {cfg.strategy.params}"))
    e = cfg.exits
    r.append(CheckResult("salidas", "ok", f"objetivos {list(e.targets)}, trailing {e.trail_span or 'no'}, "
                         f"breakeven {'sí' if e.be_after_first else 'no'}, costo {e.cost_r} R"))
    return r


async def online_checks(cfg: TraderConfig, http: httpx.AsyncClient) -> list[CheckResult]:
    """Prueba real de las credenciales (1 pedido por fuente)."""
    out: list[CheckResult] = []
    symbol = cfg.general.asset
    if cfg.finnhub_api_key:
        try:
            q = await FinnhubQuotes(FinnhubClient(cfg.finnhub_api_key, http, RateLimiter(5))).get_quote(symbol)
            out.append(CheckResult("Finnhub (en línea)", "ok", f"clave válida; {symbol} ${q.price:,.2f}"))
        except SourceError as e:
            out.append(CheckResult("Finnhub (en línea)", "error", str(e)))
    else:
        out.append(CheckResult("Finnhub (en línea)", "off", "sin clave: no se probó"))
    if cfg.sec_user_agent and symbol in ASSETS:
        try:
            items = await EdgarFilings(http, cfg.sec_user_agent).fetch(ASSETS[symbol], datetime.now(timezone.utc), 0)
            out.append(CheckResult("SEC EDGAR (en línea)", "ok", f"acceso correcto; {len(items)} filings relevantes en 30 días"))
        except SourceError as e:
            out.append(CheckResult("SEC EDGAR (en línea)", "error", str(e)))
    else:
        out.append(CheckResult("SEC EDGAR (en línea)", "off", "sin User-Agent o activo sin CIK: no se probó"))
    return out
