from .base import Bars, DataError, DataProvider
from .csv_provider import CsvProvider

__all__ = ["Bars", "DataError", "DataProvider", "CsvProvider", "get_provider"]


def get_provider(cfg) -> DataProvider:
    if cfg.data.provider == "csv":
        return CsvProvider(cfg.data.path)
    raise DataError(f"proveedor no soportado: {cfg.data.provider}")
