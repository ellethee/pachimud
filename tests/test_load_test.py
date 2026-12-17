"""`tools/load_test.py`: il client simulato non scambia un prompt vecchio per la risposta al comando."""

import asyncio
import importlib.util
import json
import random
from pathlib import Path
from typing import Any

spec = importlib.util.spec_from_file_location("load_test", Path(__file__).resolve().parent.parent / "tools" / "load_test.py")
assert spec and spec.loader
load_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load_test)


async def test_prompts_arrived_while_idle_are_discarded() -> None:
    bot = load_test.Bot(0, random.Random(1))
    reader: Any = asyncio.StreamReader()
    bot.reader, bot.buffer = reader, "H:1 M:1 V:1> "
    reader.feed_data(b"a rat bites you\r\nH:1 M:1 V:1> ")
    read = reader.read

    async def text(n: int) -> str:  # telnetlib3 ritorna testo, lo StreamReader di prova byte
        return (await read(n)).decode()

    reader.read = text
    await bot.idle(0.05)
    reader.feed_data(b"You look.\r\nH:2 M:2 V:2> ")
    assert await bot.read_until(load_test.PROMPT, timeout=1) == "You look.\r\nH:2 M:2 V:2> "


def test_interval_rows_are_on_disk_at_once_and_summarised(tmp_path: Path) -> None:
    mod: Any = load_test
    path = tmp_path / "run.intervalli.jsonl"
    rec = mod.Recorder(path, 10.0, 50, "sqlite", lambda: (190.0, 1.0))
    rec.start()

    def stats(gc: int, gc_mean: float) -> dict[str, Any]:
        timings = {"pulse": {"count": 40, "mean_ms": 5.0, "over_budget": 1}}
        if gc:
            timings["gc"] = {"count": gc, "mean_ms": gc_mean, "over_budget": gc - 1}
        return {"timings": timings}

    rec.latencies += [1.0, 2.0, 3.0]
    rec.sample(stats(1, 10.0), errors=0)
    first = json.loads(path.read_text())  # gia' scritta, senza aspettare la fine della prova
    assert first["n"] == 3 and first["p50"] == 2.0 and first["timings"]["gc"] == [1, 10.0, 0]

    rec.latencies += [200.0]
    rec.reset_ms = 45.0
    rec.sample(stats(3, 110.0), errors=2)
    with path.open("a") as fh:
        fh.write('{"clients": 50, "tronc')  # prova uccisa mentre scriveva
    rows = mod.read_rows(path)
    assert len(rows) == 2
    assert rows[1]["n"] == 1 and rows[1]["errors"] == 2 and rows[1]["reset_ms"] == 45.0
    assert rows[1]["timings"] == {"gc": [2, 160.0, 2]}  # solo cio' che e' successo nell'intervallo, con la sua media

    text = mod.report(rows)
    assert "50 client, sqlite, 2 intervalli" in text
    assert "reset Ravnfjord  con    200 ms (1)   senza      3 ms (1)" in text
    assert "gc 2x160ms, reset 45ms" in text
    assert mod.report([]) == "nessun intervallo registrato"
