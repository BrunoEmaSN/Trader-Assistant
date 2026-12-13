"""Agrupa velas en una temporalidad mayor (ej. 1 minuto -> 5 minutos).

    python -m trader.data.resample --input nvda_1m.csv --output data/nvda_5m.csv --rule 5min

Lee el CSV con las mismas reglas que el backtest (columnas t,o,h,l,c,v o nombres largos). Si los datos
incluyen pre/post-mercado, esas velas también se agrupan: filtralas antes si no las querés.
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from .base import DataError
from .csv_provider import CsvProvider


def resample_bars(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    agg = {"open": "first", "high": "max", "low": "min", "close": "last"}
    if "volume" in df.columns:
        agg["volume"] = "sum"
    return df.resample(rule).agg(agg).dropna(subset=["open", "high", "low", "close"])


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m trader.data.resample")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--rule", default="5min", help="regla de pandas: 5min, 15min, 1h, 1D ...")
    a = p.parse_args(argv)
    try:
        bars = CsvProvider(a.input).load("X", "?")
        out = resample_bars(bars.df, a.rule)
    except (DataError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    out.index.name = "timestamp"
    out.reset_index().assign(timestamp=lambda d: d["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")) \
        .to_csv(a.output, index=False)
    print(f"{len(bars.df)} velas -> {len(out)} velas ({a.rule}) en {a.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
