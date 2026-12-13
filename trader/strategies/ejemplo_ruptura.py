from __future__ import annotations

import pandas as pd

from .base import Strategy


class EjemploRuptura(Strategy):
    """ESTRATEGIA DE EJEMPLO: solo sirve para comprobar que el flujo completo funciona.

    Largo cuando una vela cierra por encima del máximo de las `lookback` velas anteriores.
    Entra a la apertura de la vela siguiente, con el stop en el mínimo de las últimas `lookback` velas
    y sostiene como máximo `max_hold` velas. Una operación a la vez. No es una recomendación ni
    se probó que tenga ventaja estadística.
    """
    name = "ejemplo_ruptura"
    is_example = True
    defaults = {"lookback": 20, "max_hold": 48}

    @classmethod
    def validate_params(cls, params: dict) -> dict:
        p = super().validate_params(params)
        for k, v in p.items():
            if isinstance(v, bool) or not isinstance(v, int) or v < 1:
                raise ValueError(f"{k} debe ser un entero >= 1 (recibí {v!r})")
        if p["lookback"] < 2:
            raise ValueError("lookback debe ser >= 2")
        return p

    def generate_trades(self, df: pd.DataFrame, params: dict) -> pd.DataFrame:
        p = {**self.defaults, **params}
        lb, hold = p["lookback"], p["max_hold"]
        n = len(df)
        open_, close = df["open"].to_numpy(), df["close"].to_numpy()
        prior_high = df["high"].rolling(lb).max().shift(1).to_numpy()
        lowest = df["low"].rolling(lb).min().to_numpy()

        rows, busy_until = [], -1
        for t in range(lb, n - 2):                   # hace falta la vela t+1 (entrada) y al menos una más
            if t + 1 <= busy_until or not close[t] > prior_high[t]:
                continue
            entry, stop = float(open_[t + 1]), float(lowest[t])
            if not stop < entry:
                continue
            i_entry = t + 1
            i_end = min(i_entry + hold, n - 1)
            if i_end <= i_entry:
                continue
            rows.append((i_entry, i_end, 1, entry, stop))
            busy_until = i_end
        return pd.DataFrame(rows, columns=["i_entry", "i_end", "side", "entry", "stop"])
