"""Scenari end-to-end contro il server vero: login, mondo, combattimento, riavvio con lo stesso DB."""

import asyncio
from pathlib import Path

import pytest
import yaml

from testdb import arows

from .harness import Client, Game, start_game


async def db_row(cfg: Path, name: str) -> dict:
    """Riga di `player_character` letta direttamente dal database della config."""
    return (await arows(yaml.safe_load(cfg.read_text())["database_url"], "select * from player_character where name = :name", name=name))[0]


async def relogin(game: Game, account: str) -> Client:
    """Login di un account che ha gia' un personaggio (il primo dell'elenco) fino al gioco."""
    c = await Client.connect(game.port)
    await c.say("Account name: ", account)
    await c.say("Password: ", "secret1")
    await c.say("exit (< to go back to login): ", "1")
    await c.enter_game()
    return c


async def test_play_quit_restart_and_come_back(game: Game, itest_cfg: Path) -> None:
    c = await Client.connect(game.port)
    await c.create_account_and_character("tester", "Hero")
    await c.expect("Stanza di prova")
    # prende, posa e riprende l'oggetto
    c.send("get moneta")
    await asyncio.sleep(0.3)
    c.send("drop moneta")
    await asyncio.sleep(0.3)
    c.send("get moneta")
    await asyncio.sleep(0.3)
    c.send("inventory")
    await c.expect("una moneta")
    # si muove e uccide il topo (un punto vita)
    c.send("north")
    await c.expect("Seconda stanza")
    c.send("kill topo")
    await c.expect("un topo dies.", timeout=20)
    character = next(iter(game.server.pcs.values())).character
    assert character.experience > 0
    experience = character.experience
    c.send("quit")
    await c.closed()
    await game.stop()

    row = await db_row(itest_cfg, "Hero")
    assert row["experience"] == experience and row["current_room_vnum"] == 770001

    game2 = await start_game(itest_cfg)
    try:
        c = await relogin(game2, "tester")
        await c.expect("Seconda stanza")
        assert next(iter(game2.server.pcs.values())).character.experience == experience
        c.send("inventory")
        await c.expect("una moneta")
        c.close()
    finally:
        await game2.stop()


async def test_double_login_takes_over_the_character(game: Game) -> None:
    first = await Client.connect(game.port)
    await first.create_account_and_character("tester", "Hero")
    await first.expect("Stanza di prova")
    second = await relogin(game, "tester")
    await first.expect("Another connection has taken your character.")
    assert await first.closed()
    second.send("inventory")
    await second.expect("Your inventory is empty.")
    assert [p.character.name for p in game.server.pcs.values()] == ["Hero"]
    second.close()


async def _flood_and_probe(game: Game) -> tuple[Client, float]:
    """Un client manda 5000 byte senza a capo (oltre `security.max_line_length`, 1024); poi un secondo client si collega:
    ritorna il primo e i secondi che il secondo ha impiegato a ricevere la domanda del login."""
    flooder = await Client.connect(game.port)
    await flooder.expect("Account name: ")
    flooder.writer.write("a" * 5000)
    started = asyncio.get_running_loop().time()
    other = await Client.connect(game.port)
    await other.expect("Account name: ", timeout=2)
    other.close()
    return flooder, asyncio.get_running_loop().time() - started


async def test_overlong_line_does_not_block_other_clients(game: Game) -> None:
    flooder, delay = await _flood_and_probe(game)
    assert delay < 2
    flooder.close()


async def test_overlong_line_closes_the_connection(game: Game) -> None:
    flooder, _ = await _flood_and_probe(game)
    assert await flooder.closed(timeout=3)


async def test_core_boots_and_plays_without_any_extension(game: Game) -> None:
    """Il server di prova non carica estensioni: parte, si entra in gioco e i comandi dei sistemi opzionali non esistono (comando sconosciuto, nessun errore)."""
    from pachimud.command.registry import COMMANDS

    assert not {"market", "mercato", "invasions", "invasioni", "clanlist", "cllista", "assoldo", "ransom", "runes"} & COMMANDS.keys()
    c = await Client.connect(game.port)
    await c.create_account_and_character("nuda", "Nuda")
    await c.expect("Stanza di prova")
    c.send("mercato")
    await asyncio.sleep(0.3)
    c.send("look")
    await c.expect("Stanza di prova")


async def test_two_players_creating_the_same_name_at_once(game: Game) -> None:
    """Due connessioni scelgono lo stesso nome mentre entrambe creano il personaggio: la seconda lo trova occupato (prima passava e
    al salvataggio cadeva con un IntegrityError e un traceback) e ne sceglie un altro; entrambe entrano in gioco."""

    async def account(c: Client, name: str) -> None:
        await c.say("Account name: ", name)
        await c.say("(y/n): ", "y")
        await c.say("Choose a password: ", "secret1")
        await c.say("again: ", "secret1")
        await c.say("Choice (< to go back): ", "en")

    async def finish(c: Client) -> None:
        await c.say("Choice (? for help", "human")
        await c.say("Choose your sex:", "male")
        await c.say("Choice (< to go back): ", "male")
        await c.say("Choose your class:", "warrior")
        await c.say("Choice (? for help", "warrior")
        await c.enter_game()

    first, second = await Client.connect(game.port), await Client.connect(game.port)
    await account(first, "primo")
    await account(second, "secondo")
    await first.say("Character name: ", "Gemello")
    await first.say("(y/n): ", "y")
    await first.expect("Choose your race:")
    await second.say("Character name: ", "gemello")
    await second.expect("A character with this name already exists.")
    await second.say("Character name: ", "Altro")
    await second.say("(y/n): ", "y")
    await second.expect("Choose your race:")
    await finish(first)
    await finish(second)
    assert sorted(p.character.name for p in game.server.pcs.values()) == ["Altro", "Gemello"] and game.server.creating_names == set()
    first.close()
    second.close()
