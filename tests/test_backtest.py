import json

import pandas as pd
import pytest

from trader.backtest import build_variants, export_result, run_backtest
from trader.config import load_config
from trader.data import CsvProvider
from trader.strategies import check_trades, get_strategy

# Caso construido a mano (ver cálculos en los asserts). Largo: señal en la vela 3, entrada 103, stop 99 (1R = 4).
ROWS = [(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100), (100, 103, 100, 102.5),
        (103, 104, 102, 103.5), (103.5, 107.5, 103, 107), (107, 110, 106, 109.5), (109, 109.5, 100, 100.5)]


@pytest.fixture
def known_csv(tmp_path):
    ts = pd.date_range("2026-01-05 14:30", periods=len(ROWS), freq="5min", tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    df = pd.DataFrame(ROWS, columns=["open", "high", "low", "close"])
    df.insert(0, "timestamp", ts)
    p = tmp_path / "known.csv"
    df.to_csv(p, index=False)
    return p


def cfg_for(env=None, **over):
    base = {"TRADER_STRATEGY__PARAMS": '{"lookback": 3, "max_hold": 10}', "TRADER_BACKTEST__OOS_FRACTION": "0"}
    base.update(env or {})
    return load_config(env=base, overrides=over or None)


def test_known_case_results(known_csv):
    cfg = cfg_for()
    bars = CsvProvider(known_csv).load("X", "5m").df
    res = run_backtest(cfg, bars)
    assert res.n_trades == 1 and res.dropped == 0 and list(res.segments) == ["todo el período"]
    t = res.segments["todo el período"]
    # sin parciales: sale al cierre de la vela 7 (100.5): (100.5-103)/4 = -0.625
    assert t.loc["sin parciales (salida por horario)", "expectancy_R"] == pytest.approx(-0.625, abs=1e-3)
    # 50% a 1R (+0.5) + 25% a 1.618R (+0.4045) + 25% por trailing EMA a 100.5 (-0.15625) = 0.74825
    assert t.loc["parciales según config", "expectancy_R"] == pytest.approx(0.74825, abs=1e-3)
    # con breakeven: el último 25% sale a 103 (0R) -> 0.9045
    assert t.loc["parciales + breakeven", "expectancy_R"] == pytest.approx(0.9045, abs=1e-3)


def test_costs_are_subtracted_per_trade(known_csv):
    bars = CsvProvider(known_csv).load("X", "5m").df
    res = run_backtest(cfg_for({"TRADER_EXITS__COST_R": "0.1"}), bars)
    t = res.segments["todo el período"]
    assert t.loc["sin parciales (salida por horario)", "expectancy_R"] == pytest.approx(-0.725, abs=1e-3)
    assert t.loc["parciales según config", "expectancy_R"] == pytest.approx(0.64825, abs=1e-3)


def test_changing_targets_in_config_changes_result(known_csv):
    bars = CsvProvider(known_csv).load("X", "5m").df
    base = run_backtest(cfg_for(), bars).segments["todo el período"].loc["parciales según config", "expectancy_R"]
    other = run_backtest(cfg_for({"TRADER_EXITS__TARGETS": "[[0.5, 0.5]]"}), bars) \
        .segments["todo el período"].loc["parciales según config", "expectancy_R"]
    assert base != other


def test_small_sample_warning_and_example_flag(known_csv):
    res = run_backtest(cfg_for(), CsvProvider(known_csv).load("X", "5m").df)
    assert res.strategy_is_example and any("muestra chica" in w for w in res.warnings)


def test_oos_split_assigns_by_position_and_drops_straddlers():
    import numpy as np
    n = 800
    rng = np.random.default_rng(7)
    ts = pd.date_range("2026-01-05", periods=n, freq="5min", tz="UTC")
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.004, n))))
    open_ = close.shift(1).fillna(close.iloc[0])
    bars = pd.DataFrame({"open": open_.values, "high": np.maximum(open_, close).values * 1.002,
                         "low": np.minimum(open_, close).values * 0.998, "close": close.values}, index=ts)
    cfg = load_config(env={"TRADER_BACKTEST__OOS_FRACTION": "0.5",
                           "TRADER_STRATEGY__PARAMS": '{"lookback": 5, "max_hold": 20}'})
    res = run_backtest(cfg, bars)
    assert set(res.segments) == {"en muestra", "fuera de muestra"}
    split = int(n * 0.5)
    trades = get_strategy("ejemplo_ruptura").generate_trades(bars.reset_index(drop=True), cfg.strategy.params)
    n_in = int((trades.i_end < split).sum())
    n_out = int((trades.i_entry >= split).sum())
    assert n_in > 0 and n_out > 0
    assert res.segments["en muestra"].iloc[0]["trades"] == n_in
    assert res.segments["fuera de muestra"].iloc[0]["trades"] == n_out
    assert res.dropped == len(trades) - n_in - n_out
    assert res.split_ts == ts[split]


def test_no_trades_is_reported_not_crash():
    ts = pd.date_range("2026-01-05", periods=60, freq="5min", tz="UTC")
    flat = pd.DataFrame({"open": 100.0, "high": 100.5, "low": 99.5, "close": 100.0}, index=ts)
    res = run_backtest(cfg_for(), flat)
    assert res.n_trades == 0 and any("ningún trade" in w for w in res.warnings)


def test_variants_toggle_breakeven_label():
    cfg = cfg_for()
    assert "parciales + breakeven" in build_variants(cfg.exit_cfg())
    cfg2 = cfg_for({"TRADER_EXITS__BE_AFTER_FIRST": "true"})
    assert "parciales sin breakeven" in build_variants(cfg2.exit_cfg())


def test_check_trades_rejects_bad_contracts():
    ok = pd.DataFrame([(1, 3, 1, 10.0, 9.0)], columns=["i_entry", "i_end", "side", "entry", "stop"])
    check_trades(ok, 5)
    with pytest.raises(ValueError, match="columnas"):
        check_trades(ok.drop(columns=["stop"]), 5)
    with pytest.raises(ValueError, match="fuera de rango"):
        check_trades(ok, 3)
    with pytest.raises(ValueError, match="lado equivocado"):
        check_trades(ok.assign(stop=11.0), 5)


def test_export_csv_and_json(known_csv, tmp_path):
    cfg = cfg_for()
    res = run_backtest(cfg, CsvProvider(known_csv).load("X", "5m").df)
    export_result(res, tmp_path / "r.csv", cfg)
    export_result(res, tmp_path / "r.json", cfg)
    assert "expectancy_R" in (tmp_path / "r.csv").read_text()
    data = json.loads((tmp_path / "r.json").read_text())
    assert data["meta"]["es_ejemplo"] is True and data["meta"]["variantes_comparadas"] == 3
    with pytest.raises(ValueError, match="csv o .json"):
        export_result(res, tmp_path / "r.txt", cfg)
