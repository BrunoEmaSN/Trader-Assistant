from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import Bars, DataError, DataProvider

TS_NAMES = ("timestamp", "datetime", "date", "time", "ts", "t")
ALIASES = {"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}
REQUIRED = ("open", "high", "low", "close")


class CsvProvider(DataProvider):
    """Lee velas OHLCV de un CSV propio.

    Columnas: una de timestamp/datetime/date/time/ts/t + open, high, low, close (+ volume opcional).
    También se aceptan los nombres cortos o/h/l/c/v.
    Las horas sin zona se interpretan como UTC. Los números enteros se leen como epoch (s o ms).
    Un archivo corresponde a un activo y una temporalidad: `symbol` y `timeframe` no filtran nada.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self, symbol: str, timeframe: str, start=None, end=None) -> Bars:
        if not self.path.is_file():
            raise DataError(f"no existe el archivo de datos: {self.path}. "
                            "Exportá velas a CSV (ver README, sección de datos históricos) o cambiá data.path.")
        try:
            df = pd.read_csv(self.path)
        except (OSError, pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
            raise DataError(f"no se pudo leer {self.path}: {e}") from e

        df.columns = [ALIASES.get(c, c) for c in (str(c).strip().lower() for c in df.columns)]
        tcol = next((c for c in TS_NAMES if c in df.columns), None)
        if tcol is None:
            raise DataError(f"falta la columna de fecha/hora (una de: {', '.join(TS_NAMES)}). Columnas: {list(df.columns)}")
        missing = [c for c in REQUIRED if c not in df.columns]
        if missing:
            raise DataError(f"faltan columnas: {', '.join(missing)}. Columnas: {list(df.columns)}")

        warnings: list[str] = []
        ts = self._parse_ts(df[tcol])
        keep = list(REQUIRED) + (["volume"] if "volume" in df.columns else [])
        out = df[keep].apply(pd.to_numeric, errors="coerce")
        out.index = pd.DatetimeIndex(ts, name="ts")

        nan_rows = out[list(REQUIRED)].isna().any(axis=1)
        if nan_rows.any():
            warnings.append(f"se descartaron {int(nan_rows.sum())} filas con valores no numéricos o vacíos")
            out = out[~nan_rows]
        out = out.sort_index()
        dups = out.index.duplicated(keep="last")
        if dups.any():
            warnings.append(f"se descartaron {int(dups.sum())} velas con timestamp duplicado (se conserva la última)")
            out = out[~dups]

        bad = ((out.high < out.low) | (out.high < out.open) | (out.high < out.close)
               | (out.low > out.open) | (out.low > out.close))
        if bad.any():
            warnings.append(f"{int(bad.sum())} velas tienen high/low inconsistentes con open/close (se conservan)")

        if start is not None:
            out = out[out.index >= start]
        if end is not None:
            out = out[out.index <= end]
        if len(out) == 0:
            raise DataError("no quedaron velas en el rango pedido (revisá data.start y data.end)")
        return Bars(out, warnings)

    @staticmethod
    def _parse_ts(col: pd.Series) -> pd.DatetimeIndex:
        if pd.api.types.is_numeric_dtype(col):
            unit = "ms" if col.abs().max() > 1e11 else "s"
            return pd.DatetimeIndex(pd.to_datetime(col, unit=unit, utc=True))
        ts = pd.to_datetime(col, utc=True, errors="coerce", format="ISO8601")
        if ts.isna().any():                       # no-ISO (ej. 05/01/2026 14:30): se intenta formato libre
            ts = pd.to_datetime(col, utc=True, errors="coerce", format="mixed")
        n_bad = int(ts.isna().sum())
        if n_bad:
            raise DataError(f"{n_bad} timestamps no se pudieron interpretar (ej: {col[ts.isna()].iloc[0]!r})")
        return pd.DatetimeIndex(ts)
