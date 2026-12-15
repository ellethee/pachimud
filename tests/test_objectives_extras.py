"""Contatori degli obiettivi di profilo prodotti dalle estensioni: committente, mastro artigiano, predatore di anime, signore della guerra."""

import importlib
from collections.abc import Iterator
from types import ModuleType
from types import SimpleNamespace as NS
from typing import Any

import pytest

from pachimud import objectives, registries
from pachimud.character.character import Character
from pachimud.extras import market as market_ext_module, necromancer as necro_ext
from pachimud.extras.clanwar import service as war
from pachimud.extras.market import service as market
from pachimud.extras.mercenary import service as merc
from pachimud.object.object import make_corpse_object
from test_extra_clanwar import _active, _pg as _war_pg, world as war_world  # noqa: F401 - fixture: due clan in guerra
from test_extra_market import _obj, _pg as _market_pg, srv as market_srv  # noqa: F401 - fixture: mercato con tre prototipi
from test_extra_necromancer import _necro, _skill
from test_mob_alive import mob as make_mob, player as make_player, world as mob_world  # noqa: F401 - fixture: tre stanze


@pytest.fixture
def added(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, int]]:
    """Registra le chiamate a `objectives.add` come (personaggio, contatore, quantita')."""
    calls: list[tuple[str, str, int]] = []
    monkeypatch.setattr(objectives, "add", lambda ch, counter, amount=1, **kw: calls.append((ch.name, counter, amount)))
    return calls


def test_committente_dopo_30_ore_di_servizio(mob_world: Any, added: list[tuple[str, str, int]]) -> None:
    """Il mercenario assoldato conta una sola volta, alla trentesima ora-mud."""
    hero = make_player(mob_world, 1, name="Eroe", gold=1000)
    m = make_mob(mob_world, 1, ext={merc.HIRED: {"owner": "Eroe", "hours": 28, "cost": 1}})
    mob_world.srv.pcs = {1: NS(character=hero)}
    merc.hour(mob_world.srv)
    assert added == []
    merc.hour(mob_world.srv)
    merc.hour(mob_world.srv)
    assert added == [("Eroe", "mercenary_hires", 1)] and m.ext[merc.HIRED]["hours"] == 31


@pytest.fixture
def market_ext() -> Iterator[None]:
    """L'estensione del mercato accesa; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.market.setup"))
    market_ext_module.register()
    yield
    registries.restore(snap)


def test_mastro_artigiano_produce_un_oggetto(market_ext: None, market_srv: Any, added: list[tuple[str, str, int]]) -> None:
    """Una produzione riuscita conta, una fallita no."""
    c, _ = _market_pg(market_srv, "Ann", level=40, points=9500)
    assert market.produce(c, _obj(3)) == "missing" and added == []
    ground = [_obj(1), _obj(1)]
    market_srv.the_room.objects_present = ground
    market.collect(c, ground[0], ground)
    market.collect(c, ground[0], ground)
    assert market.produce(c, _obj(2)) is None
    assert added == [("Ann", "market_products", 1)]


@pytest.fixture
def spells() -> Iterator[ModuleType]:
    """L'estensione del necromante accesa; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    module = importlib.reload(importlib.import_module("pachimud.extras.necromancer.spells"))
    necro_ext.register()
    yield module
    registries.restore(snap)


def test_predatore_di_anime_solo_cadavere_medio_non_proprio(fake_world: Any, spells: ModuleType, added: list[tuple[str, str, int]]) -> None:
    """Conta con un cadavere di livello 21+, non con uno basso ne' col proprio."""
    world, room, _ = fake_world
    ch: Character = _necro(world, room)
    low, high, own = make_corpse_object("orco", "orco", 5), make_corpse_object("troll", "troll", 5), make_corpse_object("Nec", "Nec", 5)
    low.state["level"], high.state["level"] = 10, 30
    own.state.update(level=40, pc=True)
    for corpse in (low, own, high):
        spells.extract_soul(_skill("extract_soul"), ch, corpse, 30)
    assert added == [("Nec", "souls_taken", 1)]


def test_signore_della_guerra_punteggio_e_singolo(war_world: dict[str, Any], added: list[tuple[str, str, int]]) -> None:
    """A fine guerra conta chi ha 20+ uccisioni e il cui clan ha 800+ punti."""
    w = _active(war_world)
    w.score, w.kills = {"aa": 800, "bb": 900}, {"Ada": 20, "Bo": 19, "Cy": 20}
    added.clear()
    war.finish(war_world["world"], w)
    assert added == [("Ada", "wars_finished", 1), ("Cy", "wars_finished", 1)]
    w2 = war.War(9, "aa", "bb", "active", war.now(), war.now(), war.now(), {"aa": 799, "bb": 0}, {"Ada": 50})
    added.clear()
    war.finish(war_world["world"], w2)
    assert added == []
