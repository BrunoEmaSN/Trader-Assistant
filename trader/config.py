"""Configuración por capas: defaults < config.toml < variables TRADER_* < flags de la CLI.

Los secretos (FINNHUB_API_KEY, SEC_USER_AGENT) viven solo en el entorno / .env, nunca en config.toml.
Todos los problemas se acumulan y se reportan juntos, cada uno con el nombre del campo.
"""
from __future__ import annotations

import copy
import json
import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pandas as pd

from .context.config import CADENCES, Settings as ContextSettings, load_env_file
from .exits import Cfg as ExitCfg


class ConfigError(Exception):
    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("\n".join(problems))


DEFAULTS: dict[str, dict[str, Any]] = {
    "general": {"asset": "NVDA", "timeframe": "5m", "display_tz": "America/Argentina/Buenos_Aires"},
    "context": {"alert_threshold": 70, "finnhub_max_per_min": 30,
                "db_path": "data/contexto.db", "macro_file": "data/macro_events.json"},
    "exits": {"targets": [[0.50, 1.0], [0.25, 1.618]], "trail_span": 20,
              "be_after_first": False, "cost_r": 0.0},
    "strategy": {"name": "ejemplo_ruptura", "params": {}},
    "data": {"provider": "csv", "path": "data/nvda_5m.csv", "start": "", "end": ""},
    "backtest": {"oos_fraction": 0.3},
    "alerts": {"bell": True, "desktop": False},
}
SECRET_KEYS = {"finnhub_api_key", "sec_user_agent", "api_key", "apikey", "token", "secret", "password"}
DATA_PROVIDERS = ("csv",)


@dataclass(frozen=True)
class General:
    asset: str
    timeframe: str
    display_tz: str


@dataclass(frozen=True)
class ContextCfg:
    alert_threshold: int
    finnhub_max_per_min: int
    db_path: Path
    macro_file: Path


@dataclass(frozen=True)
class ExitsCfg:
    targets: tuple[tuple[float, float], ...]
    trail_span: int | None
    be_after_first: bool
    cost_r: float


@dataclass(frozen=True)
class StrategyCfg:
    name: str
    params: dict


@dataclass(frozen=True)
class DataCfg:
    provider: str
    path: Path
    start: pd.Timestamp | None
    end: pd.Timestamp | None


@dataclass(frozen=True)
class BacktestCfg:
    oos_fraction: float


@dataclass(frozen=True)
class AlertsCfg:
    bell: bool
    desktop: bool


@dataclass(frozen=True)
class TraderConfig:
    general: General
    context: ContextCfg
    exits: ExitsCfg
    strategy: StrategyCfg
    data: DataCfg
    backtest: BacktestCfg
    alerts: AlertsCfg
    finnhub_api_key: str
    sec_user_agent: str
    config_path: Path | None

    def exit_cfg(self) -> ExitCfg:
        e = self.exits
        return ExitCfg(targets=e.targets, trail_span=e.trail_span, be_after_first=e.be_after_first,
                       cost_r=e.cost_r)

    def context_settings(self) -> ContextSettings:
        return ContextSettings(
            finnhub_key=self.finnhub_api_key, sec_user_agent=self.sec_user_agent,
            db_path=self.context.db_path, macro_file=self.context.macro_file,
            finnhub_max_per_min=self.context.finnhub_max_per_min,
            alert_threshold=self.context.alert_threshold, display_tz=self.general.display_tz)


# ---------------------------------------------------------------- carga por capas
def load_config(path: str | Path | None = None, *, env: Mapping[str, str] | None = None,
                overrides: Mapping[str, Mapping[str, Any]] | None = None,
                env_file: str | None = ".env") -> TraderConfig:
    if env is None:
        if env_file:
            load_env_file(env_file)
        env = os.environ
    problems: list[str] = []
    raw = copy.deepcopy(DEFAULTS)

    cfg_path = _find_config_file(path, env)
    if cfg_path is not None:
        try:
            file_data = tomllib.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as e:
            raise ConfigError([f"{cfg_path}: no se pudo leer el archivo ({e})"]) from e
        _merge(raw, file_data, str(cfg_path.name), problems)

    _merge(raw, _env_layer(env, problems), "variables TRADER_*", problems)
    if overrides:
        _merge(raw, overrides, "flags de la línea de comandos", problems)

    cfg = _validate(raw, env, cfg_path, problems)
    if problems:
        raise ConfigError(problems)
    return cfg  # type: ignore[return-value]


def _find_config_file(path, env) -> Path | None:
    chosen = path or env.get("TRADER_CONFIG")
    if chosen:
        p = Path(chosen).expanduser()
        if not p.is_file():
            raise ConfigError([f"config: no existe el archivo de configuración {p}"])
        return p
    default = Path("config.toml")
    return default if default.is_file() else None


def _merge(raw: dict, layer: Mapping, origin: str, problems: list[str]) -> None:
    for section, values in layer.items():
        if section not in raw:
            problems.append(f"{origin}: sección desconocida [{section}]"
                            + (" (los secretos van en .env, no en la configuración)"
                               if str(section).lower() in SECRET_KEYS else ""))
            continue
        if not isinstance(values, Mapping):
            problems.append(f"{origin}: [{section}] debe ser una tabla")
            continue
        for key, val in values.items():
            if key not in raw[section]:
                hint = " (los secretos van en .env, no en la configuración)" if key.lower() in SECRET_KEYS else ""
                problems.append(f"{origin}: clave desconocida {section}.{key}{hint}")
            else:
                raw[section][key] = val


def _env_layer(env: Mapping[str, str], problems: list[str]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for k, v in env.items():
        if not k.startswith("TRADER_") or "__" not in k:
            continue
        section, key = k[len("TRADER_"):].lower().split("__", 1)
        try:
            val: Any = json.loads(v)
        except ValueError:
            val = v
        out.setdefault(section, {})[key] = val
    return out


# ---------------------------------------------------------------- validación
def _validate(raw: dict, env: Mapping[str, str], cfg_path: Path | None, problems: list[str]):
    from .strategies import STRATEGIES  # import tardío: evita ciclos

    def err(field: str, msg: str):
        problems.append(f"{field}: {msg}")

    def as_str(field, v, *, allow_empty=False):
        if not isinstance(v, str) or (not v.strip() and not allow_empty):
            err(field, "debe ser un texto no vacío")
            return None
        return v.strip()

    def as_int(field, v, lo=None, hi=None):
        if isinstance(v, bool) or not isinstance(v, int):
            err(field, f"debe ser un número entero (recibí {v!r})")
            return None
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            err(field, f"debe estar entre {lo} y {hi} (recibí {v})")
            return None
        return v

    def as_float(field, v, lo=None, hi=None, hi_open=False):
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            err(field, f"debe ser un número (recibí {v!r})")
            return None
        if (lo is not None and v < lo) or (hi is not None and (v >= hi if hi_open else v > hi)):
            err(field, f"fuera de rango (recibí {v})")
            return None
        return float(v)

    def as_bool(field, v):
        if not isinstance(v, bool):
            err(field, f"debe ser true o false (recibí {v!r})")
            return None
        return v

    g, c, e, s, d, b, a = (raw[k] for k in ("general", "context", "exits", "strategy", "data", "backtest", "alerts"))

    asset = as_str("general.asset", g["asset"])
    tf = as_str("general.timeframe", g["timeframe"])
    if tf is not None and tf not in CADENCES:
        err("general.timeframe", f"temporalidad no soportada {tf!r}; opciones: {', '.join(CADENCES)}")
        tf = None
    tz = as_str("general.display_tz", g["display_tz"])
    if tz is not None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            err("general.display_tz", f"zona horaria desconocida {tz!r} (ej: America/Argentina/Buenos_Aires)")
            tz = None

    alert = as_int("context.alert_threshold", c["alert_threshold"], 0, 100)
    maxpm = as_int("context.finnhub_max_per_min", c["finnhub_max_per_min"], 1, 600)
    db_path = as_str("context.db_path", c["db_path"])
    macro_file = as_str("context.macro_file", c["macro_file"])

    targets = _parse_targets(e["targets"], err)
    trail = as_int("exits.trail_span", e["trail_span"], 0, 1000)
    be = as_bool("exits.be_after_first", e["be_after_first"])
    cost = as_float("exits.cost_r", e["cost_r"], lo=0.0)

    sname = as_str("strategy.name", s["name"])
    params = s["params"]
    if not isinstance(params, dict):
        err("strategy.params", "debe ser una tabla (ej: params = { lookback = 20 })")
        params = None
    elif sname is not None:
        if sname not in STRATEGIES:
            err("strategy.name", f"estrategia desconocida {sname!r}; disponibles: {', '.join(STRATEGIES)}")
        else:
            try:
                params = STRATEGIES[sname].validate_params(params)
            except ValueError as ex:
                err("strategy.params", str(ex))
                params = None

    provider = as_str("data.provider", d["provider"])
    if provider is not None and provider not in DATA_PROVIDERS:
        err("data.provider", f"proveedor no soportado {provider!r}; disponibles: {', '.join(DATA_PROVIDERS)}")
    dpath = as_str("data.path", d["path"])
    start = _parse_ts("data.start", d["start"], err)
    end = _parse_ts("data.end", d["end"], err)
    if start is not None and end is not None and start >= end:
        err("data.end", "debe ser posterior a data.start")

    oos = as_float("backtest.oos_fraction", b["oos_fraction"], lo=0.0, hi=1.0, hi_open=True)
    bell = as_bool("alerts.bell", a["bell"])
    desktop = as_bool("alerts.desktop", a["desktop"])

    if problems:
        return None
    return TraderConfig(
        general=General(asset.upper(), tf, tz),
        context=ContextCfg(alert, maxpm, Path(db_path).expanduser(), Path(macro_file).expanduser()),
        exits=ExitsCfg(targets, trail or None, be, cost),
        strategy=StrategyCfg(sname, params),
        data=DataCfg(provider, Path(dpath).expanduser(), start, end),
        backtest=BacktestCfg(oos),
        alerts=AlertsCfg(bell, desktop),
        finnhub_api_key=env.get("FINNHUB_API_KEY", "").strip(),
        sec_user_agent=env.get("SEC_USER_AGENT", "").strip(),
        config_path=cfg_path)


def _parse_targets(v, err):
    f = "exits.targets"
    if not isinstance(v, list) or not all(isinstance(t, (list, tuple)) and len(t) == 2 for t in v):
        err(f, "debe ser una lista de pares [fracción, múltiplo de R], ej: [[0.5, 1.0], [0.25, 1.618]]")
        return None
    out, ok = [], True
    for i, (frac, mult) in enumerate(v):
        if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in (frac, mult)):
            err(f, f"el par #{i + 1} debe contener números")
            ok = False
        elif not 0 < frac < 1:
            err(f, f"la fracción del par #{i + 1} debe estar entre 0 y 1 (recibí {frac})")
            ok = False
        elif mult <= 0:
            err(f, f"el múltiplo de R del par #{i + 1} debe ser positivo (recibí {mult})")
            ok = False
        else:
            out.append((float(frac), float(mult)))
    if not ok:
        return None
    if sum(f for f, _ in out) >= 1:
        err(f, "las fracciones deben sumar menos de 1 (el remanente sale por trailing u horario)")
        return None
    if any(out[i][1] >= out[i + 1][1] for i in range(len(out) - 1)):
        err(f, "los múltiplos de R deben ser estrictamente crecientes")
        return None
    return tuple(out)


def _parse_ts(field, v, err):
    if v in ("", None):
        return None
    if not isinstance(v, str):
        err(field, "debe ser una fecha en texto (AAAA-MM-DD) o vacío")
        return None
    try:
        return pd.Timestamp(v, tz="UTC") if pd.Timestamp(v).tzinfo is None else pd.Timestamp(v).tz_convert("UTC")
    except (ValueError, TypeError):
        err(field, f"fecha inválida {v!r}; usá AAAA-MM-DD")
        return None
