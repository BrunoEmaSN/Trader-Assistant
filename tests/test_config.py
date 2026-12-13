import pytest

from trader.config import ConfigError, load_config

NOENV = {}  # entorno vacío: no depende del de la máquina


def write(tmp_path, text):
    p = tmp_path / "config.toml"
    p.write_text(text)
    return p


def problems(**kw):
    with pytest.raises(ConfigError) as e:
        load_config(env=kw.pop("env", NOENV), **kw)
    return e.value.problems


def test_defaults_without_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cfg = load_config(env=NOENV)
    assert cfg.general.asset == "NVDA" and cfg.general.timeframe == "5m"
    assert cfg.exits.targets == ((0.5, 1.0), (0.25, 1.618))
    assert cfg.config_path is None and cfg.finnhub_api_key == ""


def test_layers_file_env_cli(tmp_path):
    p = write(tmp_path, '[general]\ntimeframe = "15m"\n[exits]\ncost_r = 0.1\n[backtest]\noos_fraction = 0.2\n')
    cfg = load_config(p, env={"TRADER_EXITS__COST_R": "0.25", "TRADER_BACKTEST__OOS_FRACTION": "0.4"},
                      overrides={"backtest": {"oos_fraction": 0.5}})
    assert cfg.general.timeframe == "15m"        # archivo
    assert cfg.exits.cost_r == 0.25              # env pisa archivo
    assert cfg.backtest.oos_fraction == 0.5      # CLI pisa env


def test_env_accepts_json_lists_and_bools(tmp_path):
    cfg = load_config(env={"TRADER_EXITS__TARGETS": "[[0.5, 2.0]]", "TRADER_EXITS__BE_AFTER_FIRST": "true"})
    assert cfg.exits.targets == ((0.5, 2.0),) and cfg.exits.be_after_first is True


def test_trail_span_zero_disables():
    assert load_config(env={"TRADER_EXITS__TRAIL_SPAN": "0"}).exits.trail_span is None


def test_secrets_come_only_from_env():
    cfg = load_config(env={"FINNHUB_API_KEY": " abc123 ", "SEC_USER_AGENT": "Yo yo@x.com"})
    assert cfg.finnhub_api_key == "abc123" and cfg.sec_user_agent == "Yo yo@x.com"


def test_secret_in_toml_is_rejected_with_hint(tmp_path):
    p = write(tmp_path, '[context]\nfinnhub_api_key = "abc"\n')
    ps = problems(path=p)
    assert any("context.finnhub_api_key" in x and ".env" in x for x in ps)


def test_all_problems_reported_together_with_field_names(tmp_path):
    p = write(tmp_path, '''
[general]
timeframe = "3m"
display_tz = "Marte/Olympus"
[exits]
targets = [[0.7, 1.0], [0.4, 2.0]]
cost_r = -1
[backtest]
oos_fraction = 1.5
[strategy]
name = "inexistente"
[tipo]
x = 1
[context]
alert_treshold = 5
''')
    text = "\n".join(problems(path=p))
    for field in ("general.timeframe", "general.display_tz", "exits.targets", "exits.cost_r",
                  "backtest.oos_fraction", "strategy.name", "[tipo]", "context.alert_treshold"):
        assert field in text, field


@pytest.mark.parametrize("targets,needle", [
    ("[[0.5, 2.0], [0.25, 1.0]]", "crecientes"),
    ("[[0.5, 1.0], [0.5, 2.0]]", "sumar menos de 1"),
    ("[[1.2, 1.0]]", "entre 0 y 1"),
    ("[[0.5, -1.0]]", "positivo"),
    ("[0.5, 1.0]", "lista de pares"),
])
def test_invalid_targets(tmp_path, targets, needle):
    p = write(tmp_path, f"[exits]\ntargets = {targets}\n")
    assert any(needle in x for x in problems(path=p))


def test_strategy_params_validated(tmp_path):
    p = write(tmp_path, '[strategy]\nname = "ejemplo_ruptura"\nparams = { lookback = 0, nada = 1 }\n')
    assert any("strategy.params" in x for x in problems(path=p))


def test_missing_explicit_config_file(tmp_path):
    assert any("no existe" in x for x in problems(path=tmp_path / "nope.toml"))


def test_invalid_toml(tmp_path):
    p = write(tmp_path, "[general\n")
    assert any("no se pudo leer" in x for x in problems(path=p))


def test_dates_validated(tmp_path):
    p = write(tmp_path, '[data]\nstart = "2026-02-01"\nend = "2026-01-01"\n')
    assert any("data.end" in x for x in problems(path=p))
    p = write(tmp_path, '[data]\nstart = "ayer"\n')
    assert any("data.start" in x for x in problems(path=p))


def test_context_settings_mapping():
    cfg = load_config(env={"FINNHUB_API_KEY": "k", "SEC_USER_AGENT": "a a@b.c", "TRADER_CONTEXT__ALERT_THRESHOLD": "80"})
    s = cfg.context_settings()
    assert (s.finnhub_key, s.sec_user_agent, s.alert_threshold) == ("k", "a a@b.c", 80)
