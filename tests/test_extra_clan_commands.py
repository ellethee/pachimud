"""Estensione `pachimud.extras.clan`: comandi di clan e i loro alias italiani, su un DB SQLite di prova; e, spenta, niente."""

import asyncio
import importlib
from collections.abc import Iterator
from contextlib import asynccontextmanager
from fakes import NS, command_yaml, words_i18n
from typing import Any, cast

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from pachimud.character.character import Character
from pachimud.character.models import PlayerCharacter
from pachimud import registries
from pachimud.command import discover_commands
from pachimud.command.registry import COMMANDS
from pachimud.extras import clan as extension_module
from pachimud.extras.clan import service  # noqa: F401
from pachimud.database.base import Base


clan: Any = None
"""Il modulo dei comandi, importato dalla fixture (a livello di modulo registrerebbe i comandi gia' alla raccolta dei test)."""


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    global clan
    snap = registries.snapshot()
    clan = importlib.reload(importlib.import_module("pachimud.extras.clan.commands"))
    importlib.reload(importlib.import_module("pachimud.extras.clan.setup"))
    extension_module.register()
    with command_yaml(extension_module):
        yield
    registries.restore(snap)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


class World:
    """Server finto con DB, e personaggi collegati con la loro uscita testuale."""

    def __init__(self) -> None:
        engine = create_async_engine("sqlite+aiosqlite://")
        self.factory = async_sessionmaker(engine, expire_on_commit=False)
        self.pcs: dict[Any, Any] = {}
        self.said: dict[str, list[str]] = {}
        self.i18n = NS(t=lambda k, **a: k, pick=words_i18n().pick)
        self.cfg = NS(server_name="Test")

        async def setup() -> None:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with self.factory() as s:
                for i in range(8):
                    s.add(PlayerCharacter(name=f"P{i}", account_id=i + 1, race_id="human", class_id="warrior", hit_points_current=1,
                                          hit_points_max=1, sex=1, strength=1, dexterity=1, constitution=1, intelligence=1, wisdom=1,
                                          charisma=1, mana_current=1, mana_max=1))
                await s.commit()

        run(setup())

    @asynccontextmanager
    async def get_session(self):
        async with self.factory() as session:
            yield session

    def get_player_by_character(self, name: str) -> Any:
        return self.pcs.get(name)

    def login(self, name: str, **kw: Any) -> Character:
        """Collega `name` (maiuscole come nel DB) con un giocatore finto."""
        said = self.said.setdefault(name, [])
        player = NS(language="en", t=lambda k, **a: k, send_message=said.append, tell=lambda *lines: said.extend(lines),
                    edit_text=lambda intro, max_length=0: _text("Ciao a tutti"))
        ch = Character(srv=cast(Any, self), name=name, player=cast(Any, player), **kw)
        self.pcs[name] = NS(character=ch)
        run(service.sync_online(self, name))
        return ch


async def _text(value: str) -> str:
    return value


@pytest.fixture
def world() -> World:
    discover_commands()
    return World()


def test_italian_aliases_point_to_clan_commands() -> None:
    for alias, target in {"cllista": "clanlist", "clinfo": "claninfo", "clurlo": "clanshout", "clesci": "clanleave",
                          "cldiario": "clandiary", "cldico": "clansay", "claggiungi": "clanadd", "clmercenario": "clanmerc",
                          "clvoto": "clanvote", "cltitolo": "clantitle", "clcambia": "clanlevel", "cltogli": "clanremove"}.items():
        assert COMMANDS[alias].name == target, alias
    assert "noclan" in COMMANDS


def test_immortal_founds_and_captain_manages_the_clan(world: World) -> None:
    god = world.login("P7", class_levels={"warrior": 60})
    run(clan.clanfound(god, "ab", "P0", "Alfa", "Beta"))
    assert world.said["P7"][-1] == "commands.clan.found.done"
    cap = world.login("P0")
    assert (cap.clan_id, cap.clan_social, cap.clan_captain) == ("ab", 1, True)
    run(clan.clanadd(cap, "P1"))
    run(clan.clanadd(cap, "P1"))
    assert world.said["P0"][-2:] == ["commands.clan.add.done", "commands.clan.errors.target_in_clan"]
    run(clan.clanlevel(cap, "P1", "9", "sociale"))
    run(clan.clantitle(cap, "9", "sociale", "{G}Esploratore"))
    guest = world.login("P1")
    assert (guest.clan_id, guest.clan_social, guest.clan_title) == ("ab", 9, "{G}Esploratore")
    run(clan.clanlevel(guest, "P1", "1", "sociale"))
    assert world.said["P1"][-1] == "commands.clan.errors.level"  # solo i comandanti
    run(clan.clanremove(cap, "P1"))
    assert guest.clan_id is None and world.said["P0"][-1] == "commands.clan.remove.done"
    run(clan.clanremove(cap, "P0"))
    assert world.said["P0"][-1] == "commands.clan.errors.use_leave"


def test_non_immortal_cannot_found(world: World) -> None:
    mortal = world.login("P3", class_levels={"warrior": 10})
    with command_yaml(extension_module):  # il livello 59 sta in `commands/clan.yaml`, non nel decoratore
        run(clan.clanfound(mortal, "ab", "P0", "Alfa"))
    assert world.said["P3"][-1] == "errors.level_required" and run(service.clan_by_tag(world, "ab")) is None


def test_clan_channel_needs_glory_and_excludes_aspirants_and_muted(world: World) -> None:
    run(service.found(world, "ab", "Alfa", "P0"))
    c = run(service.clan_by_tag(world, "ab"))
    for n in ("P1", "P2", "P3"):
        run(service.add_member(world, c, n))
    run(service.set_level(world, c, "P1", 9, "social"))
    run(service.set_level(world, c, "P2", 9, "social"))
    chars = {n: world.login(n) for n in ("P0", "P1", "P2", "P3", "P4")}
    run(clan.clansay(chars["P0"], "ciao"))
    assert world.said["P0"][-1] == "commands.clan.errors.glory"
    run(service.add_glory(world, c, 30))
    run(clan.clansay(chars["P3"], "ciao"))
    assert world.said["P3"][-1] == "commands.clan.errors.level"  # aspirante
    run(clan.noclan(chars["P2"]))
    assert chars["P2"].preferences == ["noclan"]
    run(clan.clansay(chars["P0"], "ciao", "a", "tutti"))
    assert world.said["P0"][-1] == "commands.clan.say.said" and world.said["P1"][-1] == "commands.clan.say.said"
    assert "commands.clan.say.said" not in world.said["P2"] and "commands.clan.say.said" not in world.said["P3"]
    assert "commands.clan.say.said" not in world.said["P4"]
    run(clan.clansay(chars["P2"], "ciao"))
    assert world.said["P2"][-1] == "commands.clan.errors.listening_off"
    run(clan.noclan(chars["P2"]))
    assert chars["P2"].preferences == []


def test_shout_diary_vote_and_leave(world: World) -> None:
    run(service.found(world, "ab", "Alfa", "P0"))
    c = run(service.clan_by_tag(world, "ab"))
    run(service.add_member(world, c, "P1"))
    cap, asp, out = world.login("P0"), world.login("P1"), world.login("P4")
    run(clan.clanshout(asp, "imposta", "evviva"))
    assert world.said["P1"][-1] == "commands.clan.errors.captain_only"
    run(clan.clanshout(cap, "imposta", "evviva"))
    run(clan.clanshout(asp))  # anche l'aspirante puo' urlare
    assert world.said["P4"][-1] == "commands.clan.shout.said"
    run(clan.clandiary(asp))
    assert world.said["P1"][-1] == "commands.clan.errors.level"  # il diario non e' per gli aspiranti
    run(clan.clandiary(cap, "scrivi"))
    run(clan.clandiary(cap))  # la prima nota non letta (l'aggiunta di P1 non c'e': la nota la scrive claggiungi)
    assert world.said["P0"][-1] == "commands.clan.diary.note"
    run(clan.clandiary(cap))
    assert world.said["P0"][-1] == "commands.clan.diary.none_unread"
    run(clan.clandiary(cap, "1"))
    run(clan.clandiary(cap, "99"))
    assert world.said["P0"][-1] == "commands.clan.diary.no_note"
    run(clan.clanvote(cap, "P0"))
    assert world.said["P0"][-1] == "commands.clan.vote.done"
    run(clan.clanvote(cap, "P1"))
    assert world.said["P0"][-1] == "commands.clan.errors.bad_candidate"
    run(clan.claninfo(cap))
    assert len(world.said["P0"]) > 5
    run(clan.clanleave(asp))
    assert asp.clan_id is None
    run(clan.claninfo(asp))
    assert world.said["P1"][-1] == "commands.clan.errors.not_in_clan"
    run(clan.clanlist(out))
    assert world.said["P4"][-2] == "commands.clan.list.header"


def test_clan_only_objects_refuse_other_clans_and_outsiders() -> None:
    from pachimud.character import equipment as eq
    from pachimud.content.flags import catalog
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto

    def item(**kw: Any) -> Object:
        return Object(GenericProto(vnum=1, object_type="OTHER", keywords="x", short_description="x", long_description="x", **kw))

    clan_item = item(extra_flags=["CLAN_ONLY"], clan_id="AB")
    assert clan_item.proto.clan_id == "ab" and catalog("object_extra")["CLAN_ONLY"].implemented
    member, other, nobody = NS(clan_id="ab", levels={}), NS(clan_id="cd", levels={}), NS(clan_id=None, levels={})
    assert [eq.clan_refuses(cast(Any, c), clan_item) for c in (member, other, nobody)] == [False, True, True]
    assert not eq.clan_refuses(cast(Any, nobody), item(extra_flags=["CLAN_ONLY"]))  # senza clan_id il flag e' inerte
    assert not eq.clan_refuses(cast(Any, nobody), item(clan_id="ab"))  # senza il flag nemmeno


def test_switched_off_there_are_no_clan_commands() -> None:
    registries.unregister_module("pachimud.extras.clan")
    assert not {"clanlist", "cllista", "clanshout", "clurlo", "noclan", "clanfound"} & COMMANDS.keys()
