from __future__ import annotations

import asyncio
import signal

from .config import Settings
from .engine import Engine
from .render import render_text


async def run_once(settings: Settings, symbol: str, tf: str) -> None:
    async with Engine(settings, symbol, tf) as eng:
        await eng.refresh_once()
        print(render_text(eng.card(), settings.display_tz))


async def run_live(settings: Settings, symbol: str, tf: str) -> None:
    from rich.console import Console
    from rich.live import Live
    from rich.panel import Panel
    from rich.text import Text

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)

    async with Engine(settings, symbol, tf) as eng:
        runner = asyncio.create_task(eng.run(stop))
        with Live(console=Console(), refresh_per_second=2, screen=True) as live:
            while not stop.is_set():
                live.update(Panel(Text(render_text(eng.card(), settings.display_tz)),
                                  title="contexto de mercado (Ctrl-C para salir)"))
                try:
                    await asyncio.wait_for(eng.dirty.wait(), timeout=5)
                except asyncio.TimeoutError:
                    pass
                eng.dirty.clear()
        await runner
