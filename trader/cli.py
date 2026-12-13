from __future__ import annotations

import argparse
import asyncio
import logging
import sys

import httpx

from .config import ConfigError, TraderConfig, load_config
from .context.config import ASSETS, CADENCES


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", default=argparse.SUPPRESS, help="ruta a config.toml (por defecto ./config.toml)")
    common.add_argument("-v", "--verbose", action="store_true", default=argparse.SUPPRESS)

    p = argparse.ArgumentParser(prog="trader", parents=[common],
                                description="Asistente de terminal: contexto de mercado, backtest y salidas parciales")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("context", parents=[common], help="ficha de contexto del activo (en vivo)")
    c.add_argument("symbol", nargs="?", help=f"activo ({', '.join(ASSETS)}); por defecto general.asset")
    c.add_argument("--tf", choices=list(CADENCES), help="temporalidad; por defecto general.timeframe")
    c.add_argument("--once", action="store_true", help="imprime una ficha y sale")

    b = sub.add_parser("backtest", parents=[common], help="backtest con comparación de salidas")
    b.add_argument("--strategy", help="nombre de la estrategia (pisa strategy.name)")
    b.add_argument("--data", help="CSV de velas (pisa data.path)")
    b.add_argument("--oos", type=float, help="fracción fuera de muestra, 0 a <1 (pisa backtest.oos_fraction)")
    b.add_argument("--export", help="guarda los resultados en .csv o .json")

    k = sub.add_parser("config", parents=[common], help="herramientas de configuración")
    ks = k.add_subparsers(dest="config_cmd", required=True)
    chk = ks.add_parser("check", parents=[common], help="valida la configuración y muestra qué fuentes están activas")
    chk.add_argument("--online", action="store_true", help="además prueba las credenciales con 1 pedido por fuente")
    return p


def _overrides(args) -> dict:
    o: dict = {}
    if getattr(args, "symbol", None):
        o.setdefault("general", {})["asset"] = args.symbol.upper()
    if getattr(args, "tf", None):
        o.setdefault("general", {})["timeframe"] = args.tf
    if getattr(args, "strategy", None):
        o.setdefault("strategy", {})["name"] = args.strategy
    if getattr(args, "data", None):
        o.setdefault("data", {})["path"] = args.data
    if getattr(args, "oos", None) is not None:
        o.setdefault("backtest", {})["oos_fraction"] = args.oos
    return o


def cmd_context(cfg: TraderConfig, once: bool) -> int:
    from .context.runner import run_live, run_once
    if cfg.general.asset not in ASSETS:
        print(f"error: el activo {cfg.general.asset} no tiene contexto disponible "
              f"(soportados: {', '.join(ASSETS)})", file=sys.stderr)
        return 1
    fn = run_once if once or not sys.stdout.isatty() else run_live
    asyncio.run(fn(cfg.context_settings(), cfg.general.asset, cfg.general.timeframe))
    return 0


def cmd_backtest(cfg: TraderConfig, export: str | None) -> int:
    from .backtest import export_result, render_backtest, run_backtest
    from .data import DataError, get_provider
    try:
        bars = get_provider(cfg).load(cfg.general.asset, cfg.general.timeframe, cfg.data.start, cfg.data.end)
        res = run_backtest(cfg, bars.df)
    except (DataError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    render_backtest(res, cfg, bars.warnings)
    if export:
        try:
            export_result(res, export, cfg)
        except (ValueError, OSError) as e:
            print(f"error al exportar: {e}", file=sys.stderr)
            return 1
        print(f"Resultados guardados en {export}")
    return 0


def cmd_config_check(cfg: TraderConfig, online: bool) -> int:
    from .checks import offline_checks, online_checks
    print("Configuración válida.\n")
    results = offline_checks(cfg)
    if online:
        async def go():
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as http:
                return await online_checks(cfg, http)
        results += asyncio.run(go())
    for r in results:
        print(r.line())
    print("\nLeyenda: ✓ ok · ! aviso · ○ deshabilitado · ✗ error")
    return 1 if any(r.status == "error" for r in results) else 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO if getattr(args, "verbose", False) else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr)
    try:
        cfg = load_config(getattr(args, "config", None), overrides=_overrides(args))
    except ConfigError as e:
        print("Configuración inválida:", file=sys.stderr)
        for line in e.problems:
            print(f"  - {line}", file=sys.stderr)
        return 2
    if args.cmd == "context":
        return cmd_context(cfg, args.once)
    if args.cmd == "backtest":
        return cmd_backtest(cfg, args.export)
    return cmd_config_check(cfg, args.online)


if __name__ == "__main__":
    sys.exit(main())
