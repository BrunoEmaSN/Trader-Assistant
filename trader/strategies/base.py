from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

REQUIRED_COLUMNS = ("i_entry", "i_end", "side", "entry", "stop")


class Strategy(ABC):
    """Una estrategia solo decide ENTRADAS: dónde entrar, dónde está el stop y hasta cuándo sostener.

    Contrato de salida: DataFrame con i_entry, i_end (posiciones en `df`), side (+1 largo / -1 corto),
    entry y stop (precios). Las salidas parciales las resuelve `trader.exits`.
    """
    name: str
    is_example: bool = False
    defaults: dict = {}

    @classmethod
    def validate_params(cls, params: dict) -> dict:
        unknown = set(params) - set(cls.defaults)
        if unknown:
            raise ValueError(f"parámetros desconocidos para {cls.name}: {sorted(unknown)}; "
                             f"válidos: {sorted(cls.defaults)}")
        return {**cls.defaults, **params}

    @abstractmethod
    def generate_trades(self, df: pd.DataFrame, params: dict) -> pd.DataFrame: ...


def check_trades(trades: pd.DataFrame, n_bars: int) -> pd.DataFrame:
    missing = [c for c in REQUIRED_COLUMNS if c not in trades.columns]
    if missing:
        raise ValueError(f"la estrategia devolvió trades sin las columnas: {missing}")
    if len(trades) == 0:
        return trades
    if not ((trades.i_entry >= 0) & (trades.i_entry < trades.i_end) & (trades.i_end < n_bars)).all():
        raise ValueError("la estrategia devolvió trades con índices fuera de rango o i_entry >= i_end")
    if not trades.side.isin([1, -1]).all():
        raise ValueError("side debe ser +1 (largo) o -1 (corto)")
    long_ok = (trades.side == 1) & (trades.stop < trades.entry)
    short_ok = (trades.side == -1) & (trades.stop > trades.entry)
    if not (long_ok | short_ok).all():
        raise ValueError("hay trades con el stop del lado equivocado de la entrada")
    return trades
