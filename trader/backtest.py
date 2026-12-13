from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path

import pandas as pd

from .config import TraderConfig
from .exits import BASELINE, Cfg as ExitCfg, compare
from .strategies import check_trades, get_strategy

MIN_TRADES = 30


@dataclass
class BacktestResult:
    segments: dict[str, pd.DataFrame]
    n_bars: int
    n_trades: int
    dropped: int
    variants: list[str]
    warnings: list[str] = field(default_factory=list)
    strategy_is_example: bool = False
    split_ts: pd.Timestamp | None = None
    first_ts: pd.Timestamp | None = None
    last_ts: pd.Timestamp | None = None


def build_variants(exits: ExitCfg) -> dict[str, ExitCfg]:
    toggled = replace(exits, be_after_first=not exits.be_after_first)
    return {
        "sin parciales (salida por horario)": replace(BASELINE, cost_r=exits.cost_r),
        "parciales según config": exits,
        "parciales + breakeven" if toggled.be_after_first else "parciales sin breakeven": toggled,
    }


def run_backtest(cfg: TraderConfig, bars: pd.DataFrame) -> BacktestResult:
    ts = bars.index
    df = bars.reset_index(drop=True)
    strategy = get_strategy(cfg.strategy.name)
    trades = check_trades(strategy.generate_trades(df, cfg.strategy.params), len(df)).reset_index(drop=True)
    variants = build_variants(cfg.exit_cfg())

    warnings: list[str] = []
    split_ts = None
    dropped = 0
    oos = cfg.backtest.oos_fraction
    if oos > 0 and len(trades):
        split_idx = int(len(df) * (1 - oos))
        split_ts = ts[min(split_idx, len(ts) - 1)]
        in_s = trades[trades.i_end < split_idx]
        out_s = trades[trades.i_entry >= split_idx]
        dropped = len(trades) - len(in_s) - len(out_s)   # trades que cruzan el corte: no se asignan a ningún tramo
        parts = {"en muestra": in_s, "fuera de muestra": out_s}
    else:
        parts = {"todo el período": trades}

    if len(trades) == 0:
        warnings.append("la estrategia no generó ningún trade con estos datos y parámetros")
    segments: dict[str, pd.DataFrame] = {}
    for name, tr in parts.items():
        segments[name] = compare(df, tr, variants) if len(tr) else pd.DataFrame(
            {"trades": [0] * len(variants)}, index=list(variants))
        if 0 < len(tr) < MIN_TRADES:
            warnings.append(f"{name}: solo {len(tr)} trades (<{MIN_TRADES}); muestra chica, los resultados no son concluyentes")
    return BacktestResult(segments, len(df), len(trades), dropped, list(variants), warnings,
                          strategy.is_example, split_ts, ts[0], ts[-1])


# ---------------------------------------------------------------- salida
def render_backtest(res: BacktestResult, cfg: TraderConfig, data_warnings: list[str] | None = None) -> None:
    from rich.console import Console
    from rich.table import Table

    console = Console(width=max(shutil.get_terminal_size((120, 24)).columns, 100))
    e = cfg.exits
    console.print(f"[bold]Backtest[/bold] · estrategia: {cfg.strategy.name} {cfg.strategy.params}")
    console.print(f"Datos: {res.n_bars} velas · {res.first_ts:%Y-%m-%d %H:%M} → {res.last_ts:%Y-%m-%d %H:%M} UTC")
    console.print(f"Salidas: objetivos {list(e.targets)} · trailing EMA {e.trail_span or 'desactivado'} · "
                  f"breakeven {'sí' if e.be_after_first else 'no'} · costo {e.cost_r} R por trade")
    console.print(f"Trades generados: {res.n_trades} · variantes de salida comparadas: {len(res.variants)}"
                  + (f" · fuera de ambos tramos (cruzan el corte): {res.dropped}" if res.dropped else ""))
    if res.split_ts is not None:
        console.print(f"Corte en muestra / fuera de muestra: {res.split_ts:%Y-%m-%d %H:%M} UTC")
    if res.strategy_is_example:
        console.print("[bold yellow]ESTRATEGIA DE EJEMPLO: solo verifica que el flujo funciona; "
                      "sus resultados no dicen nada sobre ningún activo.[/bold yellow]")
    for w in (data_warnings or []):
        console.print(f"[yellow]datos:[/yellow] {w}")

    cols = [("trades", "{:.0f}"), ("win_rate", "{:.3f}"), ("expectancy_R", "{:.3f}"),
            ("total_R", "{:.2f}"), ("profit_factor", "{:.2f}"), ("max_dd_R", "{:.2f}")]
    for seg, table in res.segments.items():
        t = Table(title=f"Tramo: {seg}", title_justify="left")
        t.add_column("variante de salida")
        for c, _ in cols:
            t.add_column(c, justify="right")
        for name, row in table.iterrows():
            cells = []
            for c, fmt in cols:
                v = row.get(c)
                cells.append("-" if v is None or pd.isna(v) else fmt.format(v))
            t.add_row(str(name), *cells)
        console.print(t)
    for w in res.warnings:
        console.print(f"[yellow]aviso:[/yellow] {w}")


def export_result(res: BacktestResult, path: str | Path, cfg: TraderConfig) -> None:
    path = Path(path)
    records = []
    for seg, table in res.segments.items():
        for name, row in table.iterrows():
            records.append({"tramo": seg, "variante": name,
                            **{k: (None if pd.isna(v) else float(v)) for k, v in row.items()}})
    if path.suffix.lower() == ".json":
        meta = {"estrategia": cfg.strategy.name, "params": cfg.strategy.params,
                "es_ejemplo": res.strategy_is_example, "velas": res.n_bars, "trades": res.n_trades,
                "variantes_comparadas": len(res.variants), "avisos": res.warnings,
                "salidas": {"targets": cfg.exits.targets, "trail_span": cfg.exits.trail_span,
                            "be_after_first": cfg.exits.be_after_first, "cost_r": cfg.exits.cost_r}}
        path.write_text(json.dumps({"meta": meta, "resultados": records}, indent=2, ensure_ascii=False,
                                   default=str), encoding="utf-8")
    elif path.suffix.lower() == ".csv":
        pd.DataFrame(records).to_csv(path, index=False)
    else:
        raise ValueError("--export debe terminar en .csv o .json")
