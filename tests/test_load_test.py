"""`tools/load_test.py`: il client simulato non scambia un prompt vecchio per la risposta al comando."""

import asyncio
import random
import importlib.util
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
