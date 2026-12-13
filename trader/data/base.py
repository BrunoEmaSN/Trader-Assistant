from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pandas as pd


class DataError(Exception):
    """Problema con los datos históricos (archivo ausente, columnas, formato)."""


@dataclass
class Bars:
    df: pd.DataFrame                      # índice DatetimeIndex UTC; columnas open, high, low, close[, volume]
    warnings: list[str] = field(default_factory=list)


class DataProvider(ABC):
    @abstractmethod
    def load(self, symbol: str, timeframe: str, start: pd.Timestamp | None = None,
             end: pd.Timestamp | None = None) -> Bars: ...
