import pandas as pd
import pytest

from trader.data import CsvProvider, DataError

HEAD = "timestamp,open,high,low,close,volume\n"


def prov(tmp_path, text, name="d.csv"):
    p = tmp_path / name
    p.write_text(text)
    return CsvProvider(p)


def test_parses_iso_with_and_without_zone(tmp_path):
    b = prov(tmp_path, HEAD + "2026-01-05T14:30:00Z,1,2,0.5,1.5,10\n2026-01-05 14:35:00,1.5,2,1,1.8,5\n").load("X", "5m")
    assert str(b.df.index.tz) == "UTC" and len(b.df) == 2 and b.df.index[1].minute == 35


def test_epoch_seconds_and_ms(tmp_path):
    s = prov(tmp_path, "time,Open,High,Low,Close\n1767623400,1,2,0.5,1.5\n").load("X", "5m")
    m = prov(tmp_path, "time,Open,High,Low,Close\n1767623400000,1,2,0.5,1.5\n", "m.csv").load("X", "5m")
    assert s.df.index[0] == m.df.index[0] == pd.Timestamp("2026-01-05 14:30", tz="UTC")


def test_sorts_dedupes_and_warns(tmp_path):
    b = prov(tmp_path, HEAD + "2026-01-05T14:35:00Z,1,2,0.5,1.5,1\n2026-01-05T14:30:00Z,1,2,0.5,1.2,1\n"
                            "2026-01-05T14:35:00Z,1,2,0.5,1.9,1\n2026-01-05T14:40:00Z,x,2,0.5,1.9,1\n").load("X", "5m")
    assert list(b.df.close) == [1.2, 1.9]
    assert any("duplicado" in w for w in b.warnings) and any("no numéricos" in w for w in b.warnings)


def test_inconsistent_ohlc_warns_but_keeps(tmp_path):
    b = prov(tmp_path, HEAD + "2026-01-05T14:30:00Z,1,0.9,0.5,1.5,1\n").load("X", "5m")
    assert len(b.df) == 1 and any("inconsistentes" in w for w in b.warnings)


def test_start_end_filter_and_empty_range(tmp_path):
    p = prov(tmp_path, HEAD + "2026-01-05T14:30:00Z,1,2,0.5,1.5,1\n2026-01-06T14:30:00Z,1,2,0.5,1.5,1\n")
    b = p.load("X", "5m", start=pd.Timestamp("2026-01-06", tz="UTC"))
    assert len(b.df) == 1
    with pytest.raises(DataError, match="rango"):
        p.load("X", "5m", start=pd.Timestamp("2030-01-01", tz="UTC"))


@pytest.mark.parametrize("text,needle", [
    ("open,high,low,close\n1,2,0.5,1\n", "fecha/hora"),
    (HEAD.replace(",close", "") + "2026-01-05T14:30:00Z,1,2,0.5,1\n", "faltan columnas"),
    (HEAD + "no-es-fecha,1,2,0.5,1.5,1\n", "timestamps"),
])
def test_bad_files(tmp_path, text, needle):
    with pytest.raises(DataError, match=needle):
        prov(tmp_path, text).load("X", "5m")


def test_missing_file(tmp_path):
    with pytest.raises(DataError, match="no existe"):
        CsvProvider(tmp_path / "nada.csv").load("X", "5m")


def test_short_column_names(tmp_path):
    b = prov(tmp_path, "t,o,h,l,c,v\n1767623400000,1,2,0.5,1.5,10\n1767623700000,1.5,2,1,1.8,5\n").load("X", "5m")
    assert list(b.df.columns) == ["open", "high", "low", "close", "volume"] and len(b.df) == 2


def test_resample_one_minute_to_five(tmp_path):
    from trader.data.resample import main as resample_main
    rows = "\n".join(f"{1767623400000 + i * 60000},{100 + i},{101 + i},{99 + i},{100.5 + i},{10}" for i in range(7))
    src = tmp_path / "m1.csv"
    src.write_text("t,o,h,l,c,v\n" + rows + "\n")
    out = tmp_path / "m5.csv"
    assert resample_main(["--input", str(src), "--output", str(out), "--rule", "5min"]) == 0
    b = CsvProvider(out).load("X", "5m").df
    first = b.iloc[0]          # velas 0..4 (14:30-14:34 UTC)
    assert (first.open, first.high, first.low, first.close, first.volume) == (100, 105, 99, 104.5, 50)
    assert len(b) == 2 and b.iloc[1].volume == 20
