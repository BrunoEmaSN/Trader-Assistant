from .base import REQUIRED_COLUMNS, Strategy, check_trades
from .ejemplo_ruptura import EjemploRuptura

# Registro por nombre: es lo que se elige en config.toml ([strategy] name = "...").
STRATEGIES: dict[str, type[Strategy]] = {EjemploRuptura.name: EjemploRuptura}


def get_strategy(name: str) -> Strategy:
    try:
        return STRATEGIES[name]()
    except KeyError:
        raise ValueError(f"estrategia desconocida {name!r}; disponibles: {', '.join(STRATEGIES)}") from None


__all__ = ["REQUIRED_COLUMNS", "STRATEGIES", "Strategy", "check_trades", "get_strategy"]
