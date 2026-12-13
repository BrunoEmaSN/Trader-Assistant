"""Uso directo del módulo de contexto: python -m trader.context NVDA --tf 5m"""
from __future__ import annotations

import argparse
import asyncio
import logging
import sys

from .config import ASSETS, CADENCES, Settings
from .runner import run_live, run_once


def main() -> None:
    p = argparse.ArgumentParser(prog="trader.context", description="Ficha de contexto de mercado por activo")
    p.add_argument("symbol", nargs="?", default="NVDA", help=f"activo ({', '.join(ASSETS)})")
    p.add_argument("--tf", default="5m", choices=list(CADENCES))
    p.add_argument("--once", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING, stream=sys.stderr)
    fn = run_once if args.once or not sys.stdout.isatty() else run_live
    try:
        asyncio.run(fn(Settings.from_env(), args.symbol.upper(), args.tf))
    except ValueError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
