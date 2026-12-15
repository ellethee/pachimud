"""Salvataggi che falliscono sul server vero (database dei test): niente personaggi a meta', un errore non ferma gli altri, il gioco
ritenta e non perde le modifiche fatte mentre il database scrive (`docs/backup.md`)."""

import asyncio
import re
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from pachimud.character.character import Character
from pachimud.objectives import service as objectives
from pachimud.server.tick import Ticker

from .harness import START_ROOM, Client, Game
from .test_ext_state import _rows, runes_cfg, runes_game  # noqa: F401  (le fixture del server con le rune)


async def _join(game: Game, account: str, name: str) -> tuple[Client, Character]:
    """Un giocatore nuovo in gioco e il suo personaggio, salvato."""
    c = await Client.connect(game.port)
    await c.create_account_and_character(account, name)
    ch = next(p.character for p in game.server.pcs.values() if p.character.name == name)
    await ch.save_if_dirty()
    return c, ch


async def _gold(cfg: Path) -> dict[str, int]:
    """Oro di ogni personaggio sul database."""
    return dict(await _rows(cfg, "select name, gold from player_character"))  # type: ignore[arg-type]


async def _broken(*_: object, **__: object) -> None:
    """Il database cade a meta' del salvataggio."""
    raise OSError("database caduto")


async def test_a_failed_save_writes_nothing_and_is_retried(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Riga del personaggio e stato delle estensioni sono una transazione: se lo stato non si scrive, non si scrive nemmeno l'oro."""
    game, cfg = runes_game
    _, ch = await _join(game, "ann", "Ann")
    ch.gold, ch.ext["runes"].runes = 999, 4  # per esempio un oggetto scambiato per delle rune: le due cose insieme
    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "merge", _broken)  # cade mentre scrive lo stato delle rune, dopo la riga del personaggio
        with pytest.raises(OSError):
            await ch.save_if_dirty()
    assert ch.dirty
    assert await _gold(cfg) == {"Ann": 150} and await _rows(cfg, "select runes from ext_runes") == []
    assert await ch.save_if_dirty()
    assert await _gold(cfg) == {"Ann": 999} and await _rows(cfg, "select runes from ext_runes") == [(4,)]


async def test_a_change_while_the_database_writes_is_not_lost(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Il giocatore guadagna una moneta mentre il salvataggio aspetta il database: resta da salvare (prima si perdeva fino alla
    modifica successiva, anche oltre l'intervallo di salvataggio)."""
    game, cfg = runes_game
    _, ch = await _join(game, "ann", "Ann")
    commit = AsyncSession.commit

    async def commit_while_playing(self: AsyncSession) -> None:
        ch.gold += 1
        await commit(self)

    ch.gold = 200
    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "commit", commit_while_playing)
        assert await ch.save_if_dirty()
    assert await _gold(cfg) == {"Ann": 200} and ch.gold == 201 and ch.dirty
    assert await ch.save_if_dirty()
    assert await _gold(cfg) == {"Ann": 201}


async def test_periodic_save_one_error_or_timeout_does_not_stop_the_others(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch,
                                                                           caplog: pytest.LogCaptureFixture) -> None:
    """Ann: il database da' errore; Cat: non risponde (oltre `save_timeout`); Bob si salva lo stesso. I due errori sono nel log col
    nome, i personaggi restano da salvare e il giro dopo li salva."""
    game, cfg = runes_game
    players = {name: (await _join(game, name.lower(), name))[1] for name in ("Ann", "Bob", "Cat")}
    for n, ch in enumerate(players.values(), start=1):
        ch.gold = n * 100
    write_row = Character.write_row

    async def flaky(self: Character, session: AsyncSession, **kwargs: object) -> object:
        if self.name == "Ann":
            raise OSError("database caduto")
        if self.name == "Cat":
            await asyncio.sleep(10)
        return await write_row(self, session, **kwargs)  # type: ignore[arg-type]

    game.server.cfg.performance.save_timeout = 0.3
    ticker = Ticker(game.server)
    with monkeypatch.context() as m:
        m.setattr(Character, "write_row", flaky)
        await ticker._save_all_characters()
    assert await _gold(cfg) == {"Ann": 150, "Bob": 200, "Cat": 150}
    assert players["Ann"].dirty and players["Cat"].dirty and not players["Bob"].dirty
    failures = [r.getMessage() for r in caplog.records if "salvataggio periodico" in r.getMessage()]
    assert any("Ann" in f for f in failures) and any("Cat" in f for f in failures)
    await ticker._save_all_characters()
    assert await _gold(cfg) == {"Ann": 100, "Bob": 200, "Cat": 300}


async def test_quit_with_a_failed_save_keeps_the_character_in_the_world(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """`quit` mentre il database e' giu': il personaggio resta nel mondo (link dead) e il salvataggio periodico lo salva quando il
    database torna (prima usciva dal mondo e le modifiche dall'ultimo salvataggio erano perse)."""
    game, cfg = runes_game
    c, ch = await _join(game, "ann", "Ann")
    ch.gold = 321
    with monkeypatch.context() as m:
        m.setattr(Character, "write_row", _broken)
        c.send("quit")
        assert await c.closed()
        await asyncio.sleep(0.2)
    assert "Ann" in game.server.linkdead and await _gold(cfg) == {"Ann": 150}
    await Ticker(game.server)._save_all_characters()
    assert await _gold(cfg) == {"Ann": 321}


async def test_linkdead_leaving_with_a_failed_save_stays_until_saved(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Un link dead che scade col database giu' resta nel mondo e si riprova al giro dopo; con il database di nuovo su esce salvato."""
    game, cfg = runes_game
    c, ch = await _join(game, "ann", "Ann")
    c.close()
    await asyncio.sleep(0.2)
    assert "Ann" in game.server.linkdead
    ch.gold = 444
    with monkeypatch.context() as m:
        m.setattr(Character, "write_row", _broken)
        await game.server.retire_linkdead("Ann")
    assert "Ann" in game.server.linkdead and ch in ch.room.characters_present
    await game.server.retire_linkdead("Ann")
    assert "Ann" not in game.server.linkdead and await _gold(cfg) == {"Ann": 444}


async def test_periodic_save_failures_alert_the_immortals_once_and_on_recovery(runes_game: tuple[Game, Path],
                                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    """Personaggi, stanze `SAVE_ROOM` e obiettivi che il database rifiuta: gli immortali collegati hanno un avviso per tipo quando
    cominciano a fallire, nessuno mentre continuano, uno quando tornano a salvarsi; i mortali non vedono nulla."""
    game, cfg = runes_game
    god_client, god = await _join(game, "odin", "Odin")
    ann_client, ann = await _join(game, "ann", "Ann")
    god.set_class_level("warrior", 51)
    await god.save_if_dirty()
    game.server.room(START_ROOM).flags.append("SAVE_ROOM")
    ticker = Ticker(game.server)
    ann.gold = 500
    account = objectives.account_of(ann)
    assert account is not None
    objectives.DIRTY[account.id] = account
    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "commit", _broken)
        for _ in range(2):  # il secondo giro fallisce ancora: nessun avviso nuovo
            await ticker._save_all_characters()
            await ticker.save_rooms()
    await ticker._save_all_characters()
    await ticker.save_rooms()
    text = await god_client.expect(f"saved again: the SAVE_ROOM rooms {START_ROOM}.")
    assert text.count("periodic save failed") == 3 and text.count("saved again") == 3, text
    assert re.search(r"failed for the characters: [^.]*Ann", text) and re.search(r"saved again: the characters [^.]*Ann", text)
    assert f"failed for the SAVE_ROOM rooms: {START_ROOM}." in text
    assert re.search(r"failed for the objectives of the accounts: [^.]*ann", text) and re.search(r"saved again: the objectives of the accounts [^.]*ann", text)  # al login `stacanovista` segna anche altri account
    assert (await _gold(cfg))["Ann"] == 500
    ann_client.send("save")
    assert "Sysmess" not in await ann_client.expect("engraved on the tablets")


async def test_row_and_extension_states_are_copied_at_the_same_instant(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    """Il gioco cambia oro e rune MENTRE il database risponde (durante il `flush`): sul database restano insieme i valori di prima, non l'oro
    di prima e le rune nuove (la copia della riga e quella dello stato dell'estensione si prendono nello stesso istante)."""
    game, cfg = runes_game
    _, ch = await _join(game, "ann", "Ann")
    ch.gold, ch.ext["runes"].runes = 10, 10
    flush, changed = AsyncSession.flush, []

    async def flushing(self: AsyncSession, *args: object, **kwargs: object) -> None:
        if not changed:  # il giocatore agisce mentre il salvataggio aspetta il database
            changed.append(1)
            ch.gold, ch.ext["runes"].runes = 20, 20
        await flush(self, *args, **kwargs)  # type: ignore[arg-type]

    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "flush", flushing)
        await ch.save_to_db()
    (gold,), (runes,) = await _rows(cfg, "select gold from player_character"), await _rows(cfg, "select runes from ext_runes")
    assert gold == runes, (gold, runes)
    await ch.save_if_dirty()  # il cambio fatto durante l'attesa resta da salvare e arriva al salvataggio dopo
    assert await _rows(cfg, "select gold from player_character") == [(20,)] and await _rows(cfg, "select runes from ext_runes") == [(20,)]
