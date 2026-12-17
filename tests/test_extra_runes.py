"""Estensione `pachimud.extras.runes` (manuale 7.8-7.12): rune, oggetti runati e personali, sacrificio; e, spenta, niente."""

import importlib
from collections.abc import Iterator

import asyncio
from fakes import NS, command_yaml
from typing import Any, cast

from pachimud.character import equipment as eq
from pachimud.character.character import Character
import pytest

from pachimud import registries
from pachimud.command.registry import COMMANDS
from pachimud.extras import runes as extension_module
from pachimud.extras.runes import service as runes
from pachimud.mob.mob import Mob
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto


@pytest.fixture
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.runes.commands"))
    extension_module.register()
    with command_yaml(extension_module):
        yield
    registries.restore(snap)


def _item(rent: int = 0, extra: list[str] | None = None) -> Object:
    return Object.from_proto(GenericProto(vnum=1, keywords="anello", short_description="un anello", long_description="x",
                                          object_type="TRASH", rent=rent, extra_flags=extra or []))


def _pg(name: str, level: int = 10) -> tuple[Character, list[str]]:
    said: list[str] = []
    player = NS(language="en", t=lambda k, **a: k + "".join(f" {v}" for v in a.values()), send_message=said.append,
                tell=lambda *lines: said.extend(lines))
    room = NS(vnum=1, is_void=False, flags=[], characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    c = Character(srv=cast(Any, NS(room=lambda v: room)), name=name, account_id=1, player=cast(Any, player), class_levels={"warrior": level}, level=level)
    c.room = cast(Any, room)
    return c, said


def test_si_runa_solo_cio_che_il_manuale_permette() -> None:
    ann, _ = _pg("Ann")
    assert runes.rune_block(_item()) is None
    assert runes.rune_block(_item(extra=["NO_RUNES"])) == "no_runes"
    assert runes.rune_block(_item(rent=5000)) == "rare" and runes.rune_block(_item(rent=20000)) == "rare"
    assert runes.rune_block(_item(extra=["CLAN_ONLY"])) == "clan"
    reforged = _item()
    reforged.state["reforged"] = True
    assert runes.rune_block(reforged) == "reforged"
    ring = _item()
    assert runes.rune_object(ring, ann) is None and ring.is_runed and ring.owner == "ann"
    assert runes.rune_block(ring) == "runed"


def test_solo_il_proprietario_usa_un_oggetto_runato() -> None:
    ann, _ = _pg("Ann")
    bob, _ = _pg("Bob")
    ring = _item()
    assert not eq.owner_refuses(bob, ring)  # senza proprietario lo usano tutti
    runes.rune_object(ring, ann)
    assert eq.owner_refuses(bob, ring) and not eq.owner_refuses(ann, ring)


def test_rune_e_runati_comandi(extension: None) -> None:
    ann, said = _pg("Ann")
    ring = _item()
    runes.rune_object(ring, ann)
    ann.inventory.append(ring)
    ann.ext["runes"].runes = 7
    COMMANDS["runes"](ann)
    assert said[-1].endswith("7 1")
    COMMANDS["runed"](ann)
    assert "un anello" in said[-1]


def test_sacrificio_distrugge_e_rispetta_il_proprietario(extension: None) -> None:
    ann, said = _pg("Ann")
    bob, said_b = _pg("Bob")
    ring = _item()
    runes.rune_object(ring, ann)
    bob.inventory.append(ring)
    COMMANDS["sacrifice"](bob, "anello")
    assert "refused" in said_b[-1] and ring in bob.inventory
    ann.inventory.append(_item())
    COMMANDS["sacrifice"](ann, "anello")
    assert ann.inventory == []
    ann.room.objects_present.append(_item())  # anche un oggetto a terra
    COMMANDS["sacrifice"](ann, "anello")
    assert ann.room.objects_present == []


def test_giverunes_aggiunge_e_toglie(extension: None, monkeypatch: Any) -> None:
    ann, _ = _pg("Ann")
    ann.ext["runes"].runes = 3

    async def noop(self: Any) -> None:
        return None

    monkeypatch.setattr(Character, "save_instance", noop)
    monkeypatch.setattr("pachimud.extras.runes.commands._find_char", lambda ch, name: ann)
    god, said = _pg("God", level=70)
    asyncio.run(COMMANDS["giverunes"](god, "ann", "5"))
    assert ann.ext["runes"].runes == 8
    asyncio.run(COMMANDS["giverunes"](god, "ann", "-20"))
    assert ann.ext["runes"].runes == 0  # mai sotto zero
    mortal, _ = _pg("Mortal")
    asyncio.run(COMMANDS["giverunes"](mortal, "ann", "5"))
    assert ann.ext["runes"].runes == 0


def test_spenta_non_ci_sono_i_comandi(extension: None) -> None:
    assert {"runes", "runed", "sacrifice", "giverunes", "runeobject", "runati", "sacrifico"} <= set(COMMANDS)
    registries.unregister_module("pachimud.extras.runes")
    assert not {"runes", "runed", "sacrifice", "giverunes", "runeobject", "runati", "sacrifico"} & set(COMMANDS)


def test_le_rune_potenziano_la_cavalcatura_fino_al_tetto(extension: None) -> None:
    ann, said = _pg("Ann")
    stable = NS(mounts=[NS(mob=61)], rune_hp=20, rune_mv=10, max_runes=1)
    ann.srv = cast(Any, NS(mob_manager=NS(mobs_protos={60: NS(stable=stable)})))
    ann.save_instance = cast(Any, lambda: asyncio.sleep(0))
    horse = Mob(srv=ann.srv, name="Destriero", keywords="destriero", is_mob=True, hit_points_current=50, hit_points_max=50)
    ann.personal_mounts = {"owned": [{"mob": 61}], "active": 0}
    ann.active_mount = horse
    state = ann.ext["runes"]
    state.runes = 2
    asyncio.run(cast(Any, COMMANDS["runemount"])(ann))
    assert horse.hit_points_max == 70 and state.runes == 1 and ann.personal_mounts["owned"][0]["runes"] == 1
    asyncio.run(cast(Any, COMMANDS["runemount"])(ann))
    assert horse.hit_points_max == 70 and state.runes == 1 and said[-1].startswith("commands.runes.mount.full")
