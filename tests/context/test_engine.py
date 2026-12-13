import asyncio
import json
from datetime import datetime, timezone

import httpx

from trader.context.config import Settings
from trader.context.engine import Engine
from trader.context.render import render_text
from trader.context.sources.macro import LocalMacroCalendar

NOW = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)  # lunes 10:00 NY (mercado abierto)
TS = int(NOW.timestamp())


def make_handler(finnhub_status=200, edgar_status=200):
    def handler(req: httpx.Request) -> httpx.Response:
        host, path = req.url.host, req.url.path
        if host == "finnhub.io":
            assert req.headers["X-Finnhub-Token"] == "KEY"
            if finnhub_status != 200:
                return httpx.Response(finnhub_status)
            if path == "/api/v1/quote":
                sym = req.url.params["symbol"]
                base = {"NVDA": 180.0, "AMD": 150.0, "SMH": 300.0, "QQQ": 500.0}[sym]
                return httpx.Response(200, json={"c": base, "d": 2.0, "dp": 1.1, "h": base + 3, "l": base - 2,
                                                 "o": base + 0.5, "pc": base - 2.0, "t": TS - 20})
            if path == "/api/v1/company-news":
                return httpx.Response(200, json=[
                    {"headline": "Nvidia beats earnings estimates, raises guidance", "datetime": TS - 600,
                     "source": "Reuters", "url": "https://x/1", "related": "NVDA", "summary": "s"},
                    {"headline": "Nvidia beats earnings estimates, raises guidance!", "datetime": TS - 300,
                     "source": "Otro", "url": "https://x/2", "related": "NVDA", "summary": "dup"},
                    {"headline": "NVDA price target raised by analyst", "datetime": TS - 7200,
                     "source": "Barron's", "url": "https://x/3", "related": "NVDA", "summary": ""},
                    {"headline": "Vieja", "datetime": TS - 86400 * 30, "source": "X", "url": "", "related": ""},
                    {"headline": "", "datetime": TS},
                ])
            if path == "/api/v1/calendar/earnings":
                return httpx.Response(200, json={"earningsCalendar": [
                    {"date": "2026-12-16", "hour": "amc", "quarter": 3, "year": 2026, "symbol": "NVDA",
                     "epsEstimate": 1.2, "revenueEstimate": 5.5e10}]})
        if host == "data.sec.gov":
            assert "@" in req.headers["User-Agent"]
            if edgar_status != 200:
                return httpx.Response(edgar_status)
            return httpx.Response(200, json={"filings": {"recent": {
                "accessionNumber": ["0001045605-26-000001", "0001045605-26-000002", "0001045605-26-000003"],
                "filingDate": ["2026-12-14", "2026-12-14", "2026-12-14"],
                "acceptanceDateTime": ["2026-12-14T14:30:00.000Z", "2026-12-14T13:00:00.000Z", "2026-12-14T12:00:00.000Z"],
                "form": ["8-K", "4", "S-8"],
                "primaryDocument": ["a.htm", "b.xml", "c.htm"],
                "items": ["2.02,9.01", "", ""],
                "primaryDocDescription": ["8-K", "FORM 4", "S-8"]}}})
        return httpx.Response(404)
    return handler


def settings(tmp_path, macro=None, key="KEY", ua="Test test@example.com"):
    mf = tmp_path / "macro.json"
    mf.write_text(json.dumps(macro or []))
    return Settings(finnhub_key=key, sec_user_agent=ua, db_path=tmp_path / "c.db", macro_file=mf)


def run_once(st, handler):
    async def go():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        async with Engine(st, "NVDA", "5m", http=client, clock=lambda: NOW) as eng:
            await eng.refresh_once()
            return eng.card(), render_text(eng.card())
    return asyncio.run(go())


def test_full_card(tmp_path):
    macro = [{"name": "FOMC: decisión de tasas", "at": "2026-12-16T14:00:00-05:00", "importance": "alta"},
             {"name": "sin zona", "at": "2026-12-17T14:00:00"}]
    card, text = run_once(settings(tmp_path, macro), make_handler())

    assert card.quote.price == 180.0 and round(card.quote.gap_pct, 2) == 1.40
    assert [r.symbol for r in card.related] == ["AMD", "SMH", "QQQ"]
    titles = [h.title for h in card.headlines]
    assert len([t for t in titles if t.startswith("Nvidia beats")]) == 1          # duplicado colapsado
    assert "Vieja" not in titles and "" not in titles
    assert any(f.title == "8-K: resultados financieros; anexos" for f in card.filings)
    assert all(f.title != "S-8" for f in card.filings)                             # forma no relevante filtrada
    assert any(h.title.startswith("8-K") for h in card.highlights)
    assert [e.title for e in card.events][0].startswith("FOMC") or "Resultados" in card.events[0].title
    assert len(card.events) == 2                                                   # earnings + FOMC (el inválido se saltea)
    for needle in ("NVDA", "PRECIO", "DESTACADO", "PRÓXIMOS EVENTOS", "TITULARES", "FILINGS SEC",
                   "sec-edgar ✓", "finnhub-precio ✓", "no es una recomendación"):
        assert needle in text, needle
    assert "abierto" in text


def test_degrades_when_a_source_fails(tmp_path):
    card, text = run_once(settings(tmp_path), make_handler(finnhub_status=500))
    assert card.quote is None
    assert card.health["finnhub-precio"].ok is False
    assert card.health["sec-edgar"].ok is True
    assert any(f.title.startswith("8-K") for f in card.filings)    # EDGAR sigue funcionando
    assert "finnhub-precio ✗" in text and "sec-edgar ✓" in text


def test_disabled_without_keys(tmp_path):
    card, text = run_once(settings(tmp_path, key="", ua=""), make_handler())
    assert card.health["finnhub-precio"].disabled_reason
    assert card.health["sec-edgar"].disabled_reason
    assert "falta FINNHUB_API_KEY" in text


def test_auth_error_is_reported(tmp_path):
    card, _ = run_once(settings(tmp_path), make_handler(finnhub_status=401))
    assert "acceso denegado" in card.health["finnhub-noticias"].last_error


def test_macro_bad_json_is_reported_not_fatal(tmp_path):
    st = settings(tmp_path)
    st.macro_file.write_text("{no es json")
    card, _ = run_once(st, make_handler())
    assert card.health["calendario-local"].ok is False
    assert card.health["sec-edgar"].ok is True


def test_macro_skips_invalid_entries(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps([{"name": "ok", "at": "2026-12-16T14:00:00-05:00"}, {"name": "mal"}]))
    src = LocalMacroCalendar(p)
    items = asyncio.run(src.fetch(None, NOW, 0))
    assert len(items) == 1 and len(src.skipped) == 1


def test_alert_wakes_quote_jobs_only_after_warmup(tmp_path):
    async def go():
        client = httpx.AsyncClient(transport=httpx.MockTransport(make_handler()))
        async with Engine(settings(tmp_path), "NVDA", "5m", http=client, clock=lambda: NOW) as eng:
            quote_jobs = [j for j in eng.jobs if j.is_quote]
            await eng.refresh_once()                       # backlog inicial: no debe despertar nada
            assert not any(j.wake.is_set() for j in quote_jobs)
            eng.store.db.execute("DELETE FROM items WHERE kind='filing'")
            eng.store.db.commit()
            news_job = next(j for j in eng.jobs if j.name == "sec-edgar")
            await eng._run_job(news_job)                   # el 8-K "nuevo" aparece con el job ya calentado
            assert all(j.wake.is_set() for j in quote_jobs)
    asyncio.run(go())
