import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from trader.context.classify import classify_filing, classify_text
from trader.context.http import RateLimiter
from trader.context.models import ContextItem
from trader.context.relevance import score
from trader.context.store import Store

NOW = datetime(2026, 12, 14, 15, 0, tzinfo=timezone.utc)  # lunes


def item(**kw):
    base = dict(id="x", kind="news", source="s", tier=2, title="t", published_at=NOW, category="otros")
    base.update(kw)
    return ContextItem(**base)


def test_classify_text():
    assert classify_text("Nvidia beats earnings estimates") == "earnings"
    assert classify_text("US tightens export restrictions on chips to China") == "regulacion"
    assert classify_text("Analyst raises price target") == "analistas"
    assert classify_text("Nothing special here") == "otros"
    assert classify_text("Bank earnings preview") == "earnings"          # 'ban' no debe matchear 'bank'
    assert classify_text("Bank of somewhere opens branch") == "otros"


def test_classify_filing():
    assert classify_filing("8-K", "2.02,9.01") == "earnings"
    assert classify_filing("8-K", "5.02") == "evento_corporativo"
    assert classify_filing("4") == "insiders"
    assert classify_filing("10-Q") == "reporte_periodico"


def test_relevance_orders_sensibly():
    fresh_8k = item(kind="filing", tier=1, category="evento_corporativo")
    old_8k = replace(fresh_8k, published_at=NOW - timedelta(days=3))
    form4 = item(kind="filing", tier=1, category="insiders")
    analyst = item(category="analistas", title="NVDA upgraded")
    earn_news = item(category="earnings", title="NVDA earnings beat")
    assert score(fresh_8k, NOW, "NVDA") >= 70
    assert score(old_8k, NOW, "NVDA") < 70
    assert score(form4, NOW, "NVDA") < 70          # Form 4 no debe disparar alertas
    assert score(analyst, NOW, "NVDA") < 70
    assert score(earn_news, NOW, "NVDA") >= 70
    assert score(earn_news, NOW, "NVDA") <= 100


def test_store_dedupe_and_upsert():
    st = Store(":memory:")
    a = item(id="a")
    assert st.insert_if_new("NVDA", a, NOW) is True
    assert st.insert_if_new("NVDA", a, NOW) is False
    assert st.insert_if_new("AMD", a, NOW) is True   # mismo id, otro activo
    ev = item(id="e", kind="earnings", event_at=NOW + timedelta(days=2), published_at=NOW + timedelta(days=2))
    st.upsert("NVDA", ev, NOW)
    st.upsert("NVDA", replace(ev, event_at=NOW + timedelta(days=3), published_at=NOW + timedelta(days=3)), NOW)
    up = st.upcoming("NVDA", ("earnings",), NOW, NOW + timedelta(days=10))
    assert len(up) == 1 and up[0].event_at == NOW + timedelta(days=3)
    assert [i.id for i in st.recent("NVDA", "news", NOW - timedelta(hours=1))] == ["a"]


def test_rate_limiter_waits_when_window_full():
    t = {"now": 0.0}
    slept = []

    async def fake_sleep(s):
        slept.append(s)
        t["now"] += s

    async def go():
        rl = RateLimiter(2, 60, clock=lambda: t["now"], sleep=fake_sleep)
        for _ in range(3):
            await rl.acquire()

    asyncio.run(go())
    assert len(slept) == 1 and 59.9 < slept[0] < 60.1
