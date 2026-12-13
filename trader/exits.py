"""
Salidas parciales configurables, agnósticas a la estrategia y al activo (módulo `trader.exits`).

Idea base (video de Alex Ruiz): cerrar el trade en tramos, por ejemplo 50% / 25% / 25%.
Este módulo NO sabe nada de cómo entrás: solo necesita, por cada trade, que tu
estrategia le diga dónde entró y dónde está el stop. Sirve para acciones (NVDA),
forex, futuros, cripto, en cualquier timeframe.

Definiciones
  - 1R = distancia entrada -> stop.
  - Objetivos: lista de (fracción de la posición, múltiplo de R). Ej: ((0.5, 1.0), (0.25, 1.618)).
  - Remanente = 1 - suma de fracciones. Sale por trailing con EMA (opcional) o al final
    de la ventana del trade (i_end: por horario, por máximo de velas, cierre de sesión, etc.).

Convenciones realistas
  - Stop y objetivo en la misma vela: gana el stop (conservador).
  - Gaps: si la vela abre más allá del stop, se llena en la apertura (peor que el stop).
    Si abre más allá de un objetivo, se llena en la apertura (mejor que el objetivo).
  - Se evalúa desde la vela siguiente a la de entrada.
  - Costos (comisión + slippage) se descuentan como R fijo por trade (cost_r).

Datos
  - df: DataFrame con columnas open, high, low, close, con índice posicional 0..n-1.
  - Para acciones usá precios ajustados por splits (NVDA tuvo splits 4:1 en 2021 y 10:1 en 2024).
  - trades: DataFrame con columnas i_entry, i_end, side (+1 largo / -1 corto), entry, stop.
    Para solo-largo (típico en acciones) usá side = +1 siempre.
"""
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np
import pandas as pd


@dataclass
class Cfg:
    targets: Tuple[Tuple[float, float], ...] = ((0.50, 1.0), (0.25, 1.618))  # (fracción, múltiplo de R)
    trail_span: Optional[int] = 20     # EMA para el remanente; None = solo stop / fin de ventana
    be_after_first: bool = False       # mover stop a breakeven tras el primer objetivo
    cost_r: float = 0.0                # costo total ida y vuelta, en R, por trade

    def __post_init__(self):
        if sum(f for f, _ in self.targets) >= 1.0:
            raise ValueError("Las fracciones de los objetivos deben sumar menos de 1 (queda un remanente).")


BASELINE = Cfg(targets=(), trail_span=None)  # todo sale por stop o fin de ventana


def simulate_trade(o, h, l, c, ema, i_entry, i_end, side, entry, stop, cfg: Cfg) -> float:
    """Resultado del trade en R (neto de costos)."""
    risk = abs(entry - stop)
    if risk == 0:
        return 0.0

    def r_at(px):
        return (px - entry) * side / risk

    remaining, realized = 1.0, 0.0
    stop_px = stop
    n_done = 0

    for t in range(i_entry + 1, i_end + 1):
        # 1) stop primero (conservador), con gap
        if side == 1 and l[t] <= stop_px:
            realized += remaining * r_at(min(stop_px, o[t]))
            return realized - cfg.cost_r
        if side == -1 and h[t] >= stop_px:
            realized += remaining * r_at(max(stop_px, o[t]))
            return realized - cfg.cost_r

        # 2) objetivos en orden (puede tocar varios en la misma vela)
        while n_done < len(cfg.targets):
            frac, mult = cfg.targets[n_done]
            px = entry + side * mult * risk
            hit = h[t] >= px if side == 1 else l[t] <= px
            if not hit:
                break
            fill = max(px, o[t]) if side == 1 else min(px, o[t])
            realized += frac * r_at(fill)
            remaining -= frac
            n_done += 1
            if n_done == 1 and cfg.be_after_first:
                stop_px = entry  # se evalúa desde la vela siguiente

        # 3) trailing del remanente: solo cuando ya salieron todos los objetivos
        if cfg.trail_span and n_done == len(cfg.targets) and remaining > 1e-12:
            crossed = c[t] < ema[t] if side == 1 else c[t] > ema[t]
            if crossed:
                realized += remaining * r_at(c[t])
                return realized - cfg.cost_r

    # fin de la ventana: sale el remanente al cierre
    realized += remaining * r_at(c[i_end])
    return realized - cfg.cost_r


def run(df: pd.DataFrame, trades: pd.DataFrame, cfg: Cfg) -> np.ndarray:
    o, h, l, c = (df[k].values for k in ("open", "high", "low", "close"))
    span = cfg.trail_span or 1
    ema = df["close"].ewm(span=span, adjust=False).mean().values
    return np.array([
        simulate_trade(o, h, l, c, ema, int(r.i_entry), int(r.i_end), int(r.side),
                       float(r.entry), float(r.stop), cfg)
        for r in trades.itertuples()
    ])


def summary(r: np.ndarray) -> dict:
    if len(r) == 0:
        return {"trades": 0}
    eq = np.cumsum(r)
    dd = (np.maximum.accumulate(eq) - eq).max()
    wins, losses = r[r > 0], r[r < 0]
    return {
        "trades": len(r),
        "win_rate": round(float((r > 0).mean()), 3),
        "expectancy_R": round(float(r.mean()), 3),
        "total_R": round(float(r.sum()), 2),
        "profit_factor": round(float(wins.sum() / -losses.sum()), 2) if len(losses) else float("inf"),
        "max_dd_R": round(float(dd), 2),
    }


def compare(df: pd.DataFrame, trades: pd.DataFrame, variantes: Optional[dict] = None) -> pd.DataFrame:
    """Compara variantes de salida sobre los MISMOS trades de entrada."""
    variantes = variantes or {
        "baseline (sin parciales)": BASELINE,
        "50/25/25": Cfg(),
        "50/25/25 + BE": Cfg(be_after_first=True),
    }
    return pd.DataFrame({k: summary(run(df, trades, cfg)) for k, cfg in variantes.items()}).T
