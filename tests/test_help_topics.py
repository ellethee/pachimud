"""F10.11 lotto A: aiuto per argomento (`aiuto <voce>`, `?voce`, `caiuto`)."""

import asyncio
from fakes import NS
from typing import Any

from pachimud.command import discover_commands
from pachimud.command import help as help_cmd
from pachimud.command.parser import parse
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.i18n import Translator


def _character(lang: str = "it") -> tuple[Any, list[str]]:
    """Un personaggio finto con il traduttore vero; `said` raccoglie quanto gli viene scritto."""
    discover_commands()
    tr = Translator.load(PACKAGED_DEFINITIONS / "locales", "en")
    said: list[str] = []
    player = NS(language=lang, server=NS(i18n=tr), t=lambda key, **kw: tr.t(key, lang, **kw), send_message=said.append)
    ch = NS(player=player, t=player.t, tell=lambda *lines: said.extend(lines))
    return ch, said


def test_aiuto_per_argomento_per_parola_chiave_e_abbreviazione() -> None:
    ch, said = _character()
    asyncio.run(help_cmd.help(ch, "fame"))  # parola chiave
    assert said[0] == "{G}Fame e sete{x}"
    said.clear()
    asyncio.run(help_cmd.help(ch, "fame", "e", "sete"))  # titolo su piu' parole
    assert said[0] == "{G}Fame e sete{x}"
    said.clear()
    asyncio.run(help_cmd.help(ch, "mangi"))  # abbreviazione di una parola chiave
    assert said[0] == "{G}Fame e sete{x}"
    ch_en, said_en = _character("en")
    asyncio.run(help_cmd.help(ch_en, "thirst"))
    assert said_en[0] == "{G}Hunger and thirst{x}"


def test_aiuto_di_un_comando_e_voce_inesistente() -> None:
    ch, said = _character()
    asyncio.run(help_cmd.help(ch, "buy"))
    assert said[0] == "{G}buy:{x}"
    said.clear()
    asyncio.run(help_cmd.help(ch, "zzzzzz"))
    assert "zzzzzz" in said[0]


def test_punto_interrogativo_e_come_aiuto() -> None:
    func, args = parse("?fame")
    assert func is not None and func.name == "help" and args == ["fame"]


def test_caiuto_cerca_per_stringa_e_senza_stringa_elenca_le_categorie() -> None:
    ch, said = _character()
    help_cmd.help_search(ch, "sete")
    assert "Fame e sete" in said[0] and said[0].startswith("Voci di aiuto che contengono 'sete'")
    said.clear()
    help_cmd.help_search(ch, "qqqqq")
    assert said == ["Nessuna voce di aiuto contiene 'qqqqq'."]
    said.clear()
    help_cmd.help_search(ch)
    assert "Sopravvivenza" in said[0]
    said.clear()
    help_cmd.help_search(ch, "sopravvivenza")  # per categoria
    assert "Fame e sete" in said[0]


def test_testo_lungo_va_a_pagine() -> None:
    from pachimud.config.balance import balance

    asked: list[str] = []

    async def ask(*prompt: str) -> str:
        asked.append(prompt[-1])
        return ""

    ch, said = _character()
    ch.player.ask = ask
    entries = help_cmd.topic_entries(ch.player)
    long = entries[0]._replace(lines=[str(i) for i in range(balance.limits.page_lines + 3)])
    asyncio.run(help_cmd.paginate(ch, long.lines))
    assert len(said) == balance.limits.page_lines + 3 and len(asked) == 1
