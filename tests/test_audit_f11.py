"""Regressioni dell'audit 2026-11-30 (F11.1): D1, D2, D6, D7, D8, D9, D10."""

import asyncio
import gc
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest

from pachimud.database import migrate
from pachimud.object.manager import ObjectManager
from pachimud.object.schema.loader_object import GenericProto
from pachimud.server.line_reader import readline_limited


def _proto(vnum: int) -> GenericProto:
    return GenericProto(vnum=vnum, keywords="x", short_description="x", long_description="x", object_type="TRASH", wear_flags=["TAKE"])


# --- D1 ---------------------------------------------------------------------------------------------------------


class _EndlessReader:
    """Un client che manda caratteri senza mai andare a capo (o, con `text`, solo quel testo)."""

    is_binary_reader = False

    def __init__(self, text: str | None = None) -> None:
        self.reads, self.text = 0, text

    async def read(self, n: int) -> str:
        self.reads += 1
        if self.text is None:
            return "a"
        return self.text[self.reads - 1] if self.reads <= len(self.text) else ""


class _Writer:
    is_binary_writer = False

    closed = False

    def echo(self, text: str) -> None:
        pass

    def close(self) -> None:
        self.closed = True


async def test_d1_riga_senza_newline_si_ferma_al_tetto() -> None:
    reader, writer = _EndlessReader(), _Writer()
    assert await readline_limited(reader, writer, 100) is None
    assert writer.closed  # la connessione si chiude, non solo si smette di leggere
    assert reader.reads <= 102  # smette di leggere appena supera il tetto


async def test_d1_riga_normale_passa() -> None:
    assert await readline_limited(_EndlessReader("ciao\r\n"), _Writer(), 100) == "ciao"


# --- D2 ---------------------------------------------------------------------------------------------------------


def _character(manager: ObjectManager, monkeypatch: pytest.MonkeyPatch) -> Any:
    from pachimud.character.character import Character
    monkeypatch.setattr("pachimud.server.instance._instance", NS(object_manager=manager))
    ch = object.__new__(Character)
    ch.name, ch.inventory, ch.equipped, ch.kept_items, ch.safe_box = "Pocchi", [], {}, [], None
    return ch


def test_d2_voci_sconosciute_si_tengono_e_si_risalvano(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = ObjectManager(srv=cast(Any, None))  # la zona dell'anello non e' (ancora) caricata
    data = [{"vnum": 777001, "overrides": {}, "state": {}, "contents": []}, {"vnum": 5, "overrides": {}, "state": {}, "contents": []}]
    safe = [{"vnum": 777002, "overrides": {}, "state": {}, "contents": []}]
    ch = _character(manager, monkeypatch)
    ch.load_inventory(data)
    ch.load_safe_box(safe)
    assert ch.inventory == [] and ch.inventory_to_json() == data and ch.safe_box_to_json() == safe
    manager.objects_protos[5] = _proto(5)  # ora una zona si carica: l'oggetto 5 torna reale, l'altro resta tenuto
    ch = _character(manager, monkeypatch)
    ch.load_inventory(data)
    ch.load_safe_box(safe)
    assert [o.vnum for o in ch.inventory] == [5]
    assert [e["vnum"] for e in ch.inventory_to_json()] == [5, 777001] and ch.safe_box_to_json() == safe


def test_d2_prototipi_di_tutte_le_zone_all_avvio_stanze_pigre(cfg_path: Path) -> None:
    from pachimud.server.pachimud_server import PachimudServer

    srv = PachimudServer(cfg_path)
    srv.zone_manager.load_zones()
    assert 400010 in srv.object_manager.objects_protos and not srv.zone_manager.rooms


# --- D6 ---------------------------------------------------------------------------------------------------------


def test_d6_registri_non_crescono_con_gli_oggetti_usciti_dal_mondo() -> None:
    from pachimud.zone.zone import Zone

    manager, zone = ObjectManager(srv=cast(Any, None), objects_protos={1: _proto(1)}), Zone()
    obj = manager.get_new_instance(1)
    zone.objects[obj.instance_id] = obj
    assert len(manager.objects) == len(zone.objects) == 1
    del obj
    gc.collect()
    assert len(manager.objects) == len(zone.objects) == 0


def test_d6_mob_estratto_esce_da_zone_mobs(cfg_path: Path) -> None:
    from pachimud.mob.extract import extract_mob
    from pachimud.server.pachimud_server import PachimudServer

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    before = len(zone.mobs)
    assert before
    for mob in list(zone.mobs.values()):
        extract_mob(mob)
    mob = None
    gc.collect()
    assert len(zone.mobs) == 0
    zm.reset_zone(zone)  # un nuovo reset ripopola, non accumula
    assert len(zone.mobs) <= before


# --- D7 ---------------------------------------------------------------------------------------------------------


def test_d7_find_linear_su_un_anello_di_stanze_termina() -> None:
    from pachimud.fight import ranged
    from pachimud.zone.room.enums import Direction
    from test_ranged import link, street

    rooms = [street(n) for n in (1, 2, 3)]
    for i in range(3):
        link(rooms[i], rooms[(i + 1) % 3], Direction.NORTH)
    ch = NS(room=rooms[0], name="a", keywords="a")
    found = ranged.find_linear(ch, ("north", "at", "nessuno"))  # type: ignore[arg-type]
    assert found is not None and found.target is None and found.range <= ranged.MAX_THROW + 1


# --- D8 ---------------------------------------------------------------------------------------------------------


async def _noop() -> None:
    return None


def test_d8_gmcp_in_ingresso_ha_tetto_di_raffica_e_di_dimensione(monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.server import player as pl

    seen: list[str] = []
    monkeypatch.setattr(pl, "spawn", lambda coro: coro.close())
    monkeypatch.setattr(pl.gmcp_router, "dispatch", lambda package, data, p: seen.append(package) or _noop())
    p = object.__new__(pl.Player)
    p._gmcp_tokens, p._gmcp_at = float(pl.GMCP_BURST), pl.time.monotonic()
    for _ in range(100):
        p.on_gmcp("Char.Status.Get", {})
    assert len(seen) <= pl.GMCP_BURST + 1
    p._gmcp_tokens = 5.0
    seen.clear()
    p.on_gmcp("Core.Hello", {"x": "a" * (pl.GMCP_MAX_SIZE + 1)})
    assert seen == []


# --- D9 ---------------------------------------------------------------------------------------------------------


def test_d9_personaggio_gia_in_gioco_o_link_dead_si_riusa() -> None:
    from pachimud.server.login import Login

    other, dead = NS(name="Pocchi"), NS(name="Zed")
    server = NS(get_player_by_character=lambda n: NS(character=other) if n == "Pocchi" else None, linkdead={"Zed": (dead, 0)})
    login = object.__new__(Login)
    login.p = NS(server=server)  # type: ignore[assignment]
    assert login._in_world("Pocchi") is other and login._in_world("Zed") is dead and login._in_world("Nuovo") is None


# --- D10 --------------------------------------------------------------------------------------------------------


async def test_d10_cancellare_il_personaggio_cancella_clan_e_posta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from pachimud.account.models import Account
    from pachimud.character.models import PlayerCharacter
    from pachimud.extras.clan.models import Clan, ClanMember
    from pachimud.extras import clan as extension_module
    from pachimud.messages.models import MailMessage
    extension_module.register()  # il clan acceso: registra i modelli e la pulizia alla cancellazione
    url = f"sqlite+aiosqlite:///{tmp_path / 'd.db'}"
    await asyncio.to_thread(migrate.init, url)
    engine = create_async_engine(url)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def get_session():  # noqa: ANN202
        async with maker() as s:
            yield s

    monkeypatch.setattr("pachimud.server.instance._instance", NS(get_session=get_session))
    async with get_session() as s:
        account = Account(username="ann", password_hash="x")
        s.add(account)
        await s.flush()
        s.add(PlayerCharacter(name="Pocchi", account_id=account.id, **dict.fromkeys(("hit_points_current", "hit_points_max", "strength", "dexterity", "constitution", "intelligence", "wisdom", "charisma", "mana_current", "mana_max", "current_room_vnum"), 10), sex=0, class_id="warrior", race_id="human"))
        clan = Clan(name="c", tag="c")
        s.add(clan)
        await s.flush()
        s.add(ClanMember(clan_id=clan.id, name_key="pocchi", name="Pocchi", is_captain=True))
        s.add(MailMessage(recipient="pocchi", sender="x", text="segreto"))
        await s.commit()
    await PlayerCharacter.delete_by_name("Pocchi", account)
    async with get_session() as s:
        assert (await s.execute(select(ClanMember))).first() is None
        assert (await s.execute(select(MailMessage))).first() is None
    await engine.dispose()
