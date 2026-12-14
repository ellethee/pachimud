"""`give` fra due giocatori e crash fra i due salvataggi: l'oggetto o l'oro non si duplicano e non spariscono (`docs/backup.md`)."""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from pachimud.character.character import Character
from pachimud.server.tick import Ticker

from .harness import Client, Game
from .test_ext_state import _rows, runes_cfg, runes_game  # noqa: F401  (le fixture del server con le rune)
from .test_save_failures import _broken, _join

COIN = 770000


async def _db(cfg: Path) -> dict[str, tuple[int, list[int]]]:
    """Nome del personaggio -> (oro, vnum dell'inventario) letti dal database."""
    rows = await _rows(cfg, "select name, gold, inventory from player_character")
    return {name: (gold, sorted(o["vnum"] for o in (json.loads(inv) if isinstance(inv, str) else inv or []))) for name, gold, inv in rows}


async def _until(condition: Callable[[], bool]) -> None:
    """Aspetta (al massimo qualche secondo) che il comando mandato dal client abbia fatto effetto."""
    for _ in range(100):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("il comando non ha avuto effetto")


async def _pair(game: Game) -> tuple[Client, Character, Character]:
    """Ann con una moneta in mano e Bob, nella stessa stanza, entrambi salvati."""
    ann_client, ann = await _join(game, "ann", "Ann")
    _, bob = await _join(game, "bob", "Bob")
    ann_client.send("get moneta")
    await _until(lambda: bool(ann.inventory))
    await ann.save_if_dirty()
    return ann_client, ann, bob


async def _crash_after_first_commit(first: Character, second: Character, monkeypatch: pytest.MonkeyPatch) -> None:
    """Salva `first` e poi `second` come fa il giro periodico, ma il processo muore dopo il primo `commit`: i successivi falliscono."""
    commit, done = AsyncSession.commit, []

    async def dying(self: AsyncSession) -> None:
        if done:
            raise OSError("processo morto")
        done.append(1)
        await commit(self)

    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "commit", dying)
        await first.save_if_dirty()  # il primo salvataggio puo' riuscire (da solo o insieme all'altro)...
        await asyncio.gather(second.save_if_dirty(), return_exceptions=True)  # ...il secondo no


@pytest.mark.parametrize("first", ["Ann", "Bob"])
async def test_give_item_never_duplicates_or_vanishes_on_a_crash_between_saves(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch,
                                                                                first: str) -> None:
    game, cfg = runes_game
    client, ann, bob = await _pair(game)
    assert await _db(cfg) == {"Ann": (150, [COIN]), "Bob": (150, [])}
    client.send("give moneta Bob")
    await _until(lambda: bool(bob.inventory))
    assert [o.vnum for o in bob.inventory] == [COIN] and not ann.inventory
    order = (ann, bob) if first == "Ann" else (bob, ann)
    await _crash_after_first_commit(*order, monkeypatch)
    held = [vnum for _, inventory in (await _db(cfg)).values() for vnum in inventory]
    assert held == [COIN], await _db(cfg)  # una sola moneta in tutto, non zero e non due


@pytest.mark.parametrize("first", ["Ann", "Bob"])
async def test_give_coins_never_duplicates_or_vanishes_on_a_crash_between_saves(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch,
                                                                                 first: str) -> None:
    game, cfg = runes_game
    client, ann, bob = await _pair(game)
    client.send("give 100 coins Bob")
    await _until(lambda: bob.gold > 150)
    assert (ann.gold, bob.gold) == (50, 250)
    order = (ann, bob) if first == "Ann" else (bob, ann)
    await _crash_after_first_commit(*order, monkeypatch)
    assert sum(gold for gold, _ in (await _db(cfg)).values()) == 300, await _db(cfg)


async def test_a_failed_joint_save_keeps_both_pending_and_retries_them_together(runes_game: tuple[Game, Path], monkeypatch: pytest.MonkeyPatch,
                                                                               caplog: pytest.LogCaptureFixture) -> None:
    """Il database da' errore: nessuno dei due e' scritto, tutti e due risultano nell'errore del giro periodico (come ogni salvataggio
    fallito, `server/save_alerts.py`) e il giro dopo li salva insieme; un crash nel mezzo del ritentativo non li separa."""
    game, cfg = runes_game
    client, ann, bob = await _pair(game)
    client.send("give moneta Bob")
    await _until(lambda: bool(bob.inventory))
    ticker = Ticker(game.server)
    with monkeypatch.context() as m:
        m.setattr(AsyncSession, "commit", _broken)
        await ticker._save_all_characters()
    assert await _db(cfg) == {"Ann": (150, [COIN]), "Bob": (150, [])}
    assert ann.dirty and bob.dirty and len(ann._save_group()) == 2
    assert {r.getMessage().split("'")[1] for r in caplog.records if "salvataggio periodico di" in r.getMessage()} == {"Ann", "Bob"}
    await _crash_after_first_commit(ann, bob, monkeypatch)  # il primo commit riesce ed e' quello dei due insieme
    assert await _db(cfg) == {"Ann": (150, []), "Bob": (150, [COIN])}
    assert not ann._linked and not bob._linked


async def test_saves_of_linked_players_in_parallel_do_not_deadlock(runes_game: tuple[Game, Path]) -> None:
    """Passaggi in tutti e due i versi e salvataggi di ognuno in parallelo (periodico, `save`, logout): niente deadlock, niente perdite."""
    game, cfg = runes_game
    client, ann, bob = await _pair(game)
    _, cat = await _join(game, "cat", "Cat")
    for giver, taker in ((ann, bob), (bob, cat), (cat, ann), (ann, cat)):
        giver.gold -= 10
        taker.gold += 10
        giver.link_for_save(taker)
        saves = [c.save_to_db() for c in (ann, bob, cat, ann, bob, cat)] + [ann.save_if_dirty(), bob.save_if_dirty()]
        await asyncio.wait_for(asyncio.gather(*saves), 10)
        assert sum(gold for gold, _ in (await _db(cfg)).values()) == 450
    assert not (ann._linked or bob._linked or cat._linked)
