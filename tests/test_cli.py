import asyncio
import json

import httpx
import pandas as pd
import pytest

from trader.checks import online_checks
from trader.cli import main
from trader.config import load_config

ROWS = [(100, 101, 99, 100), (100, 101, 99, 100), (100, 101, 99, 100), (100, 103, 100, 102.5),
        (103, 104, 102, 103.5), (103.5, 107.5, 103, 107), (107, 110, 106, 109.5), (109, 109.5, 100, 100.5)]


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """Directorio de trabajo aislado con un CSV y un config.toml; sin claves en el entorno."""
    monkeypatch.chdir(tmp_path)
    for k in ("FINNHUB_API_KEY", "SEC_USER_AGENT", "TRADER_CONFIG"):
        monkeypatch.delenv(k, raising=False)
    ts = pd.date_range("2026-01-05 14:30", periods=len(ROWS), freq="5min", tz="UTC").strftime("%Y-%m-%dT%H:%M:%SZ")
    df = pd.DataFrame(ROWS, columns=["open", "high", "low", "close"])
    df.insert(0, "timestamp", ts)
    df.to_csv(tmp_path / "bars.csv", index=False)
    (tmp_path / "config.toml").write_text(
        '[data]\npath = "bars.csv"\n[backtest]\noos_fraction = 0\n'
        '[strategy]\nname = "ejemplo_ruptura"\nparams = { lookback = 3, max_hold = 10 }\n'
        '[context]\nmacro_file = "macro.json"\ndb_path = "ctx.db"\n')
    return tmp_path


def test_backtest_command_prints_known_numbers(workdir, capsys):
    assert main(["backtest"]) == 0
    out = capsys.readouterr().out
    for needle in ("ESTRATEGIA DE EJEMPLO", "-0.625", "0.748", "0.904", "variantes de salida comparadas: 3"):
        assert needle in out, needle


def test_backtest_flags_override_config_and_export(workdir, capsys):
    assert main(["backtest", "--oos", "0", "--export", "res.json"]) == 0
    data = json.loads((workdir / "res.json").read_text())
    assert data["meta"]["trades"] == 1


def test_config_flag_after_subcommand(workdir, capsys):
    alt = workdir / "alt.toml"
    alt.write_text('[data]\npath = "bars.csv"\n[backtest]\noos_fraction = 0\n'
                   '[strategy]\nparams = { lookback = 3, max_hold = 10 }\n[exits]\ncost_r = 0.1\n')
    assert main(["backtest", "--config", str(alt)]) == 0
    assert "-0.725" in capsys.readouterr().out


def test_invalid_config_names_the_field_and_exits_2(workdir, capsys):
    (workdir / "config.toml").write_text('[general]\ntimeframe = "3m"\n[exits]\ncost_r = -1\n')
    assert main(["backtest"]) == 2
    err = capsys.readouterr().err
    assert "general.timeframe" in err and "exits.cost_r" in err


def test_backtest_missing_data_gives_actionable_error(workdir, capsys):
    assert main(["backtest", "--data", "nada.csv"]) == 1
    assert "no existe el archivo de datos" in capsys.readouterr().err


def test_config_check_works_without_keys(workdir, capsys):
    assert main(["config", "check"]) == 0
    out = capsys.readouterr().out
    assert "Configuración válida" in out
    assert "deshabilitada: falta FINNHUB_API_KEY" in out and "deshabilitada: falta SEC_USER_AGENT" in out
    assert "bars.csv" in out


def test_config_check_with_keys_masks_secret(workdir, capsys, monkeypatch):
    monkeypatch.setenv("FINNHUB_API_KEY", "abcd1234efgh5678")
    monkeypatch.setenv("SEC_USER_AGENT", "Bruno bruno@example.com")
    assert main(["config", "check"]) == 0
    out = capsys.readouterr().out
    assert "abcd…78" in out and "abcd1234efgh5678" not in out


def test_context_without_keys_runs_and_shows_disabled_sources(workdir, capsys):
    assert main(["context", "--once"]) == 0
    out = capsys.readouterr().out
    assert "NVDA" in out and "falta FINNHUB_API_KEY" in out and "no es una recomendación" in out


def test_context_unsupported_asset(workdir, capsys):
    assert main(["context", "TSLA", "--once"]) == 1
    assert "no tiene contexto disponible" in capsys.readouterr().err


def test_online_checks_with_mocked_services():
    def handler(req: httpx.Request) -> httpx.Response:
        if req.url.host == "finnhub.io":
            if req.headers["X-Finnhub-Token"] != "GOOD":
                return httpx.Response(401)
            return httpx.Response(200, json={"c": 180.0, "d": 1, "dp": 0.5, "pc": 179, "o": 179.5, "h": 181, "l": 178, "t": 1})
        if req.url.host == "data.sec.gov":
            if "@" not in req.headers.get("User-Agent", ""):
                return httpx.Response(403)
            return httpx.Response(200, json={"filings": {"recent": {
                "accessionNumber": [], "filingDate": [], "form": [], "primaryDocument": []}}})
        return httpx.Response(404)

    async def go(key, ua):
        cfg = load_config(env={"FINNHUB_API_KEY": key, "SEC_USER_AGENT": ua})
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            return {r.name: r for r in await online_checks(cfg, http)}

    ok = asyncio.run(go("GOOD", "Yo yo@x.com"))
    assert ok["Finnhub (en línea)"].status == "ok" and ok["SEC EDGAR (en línea)"].status == "ok"
    bad = asyncio.run(go("MALA", "sin-email"))
    assert bad["Finnhub (en línea)"].status == "error" and "acceso denegado" in bad["Finnhub (en línea)"].detail
    assert bad["SEC EDGAR (en línea)"].status == "error"
