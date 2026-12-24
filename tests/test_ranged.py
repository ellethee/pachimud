"""Armi da lancio: `load`, `fire` (`shoot`), `throw`, il volo dei proiettili e i mob che corrono verso chi ha sparato."""

from fakes import NS
from typing import Any, cast

import pytest

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.command.ranged import fire_cmd, load_cmd, shoot_cmd, throw_cmd
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.fight import combat, ranged
from pachimud.mob.mob import Mob
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import FireWeaponProto, GenericProto, MissileProto, WeaponProto
from pachimud.zone.room.enums import Direction, DoorFlag, SectorType


def base(**kw: Any) -> dict[str, Any]:
    return dict(keywords=kw.pop("keywords", "x"), short_description=kw.pop("short", "un oggetto"), long_description="l", **kw)


def bow(ammo: int = 1, bonus: int = 0, **kw: Any) -> Object:
    return Object(FireWeaponProto(vnum=1, object_type="FIREWEAPON", wear_flags=["TAKE", "WIELD"], strength=1, range_bonus=bonus,
                                  ammo_type=ammo, weight=5, **base(keywords="arco", short="un arco", **kw)))


def arrow(ammo: int = 1, breaks: int = 0, **kw: Any) -> Object:
    return Object(MissileProto(vnum=kw.pop("vnum", 2), object_type="MISSILE", wear_flags=["TAKE"], break_chance=breaks, dice_count=1,
                               die_size=6, ammo_type=ammo, weight=1, **base(keywords=kw.pop("keywords", "freccia"), short="una freccia")))


def street(n: int) -> Any:
    room = NS(vnum=n, is_void=False, zone_id=1, exits={}, characters_present=[], objects_present=[], echo=lambda *a, **k: None,
              sector_type=SectorType.FIELD, flags=[])

    def enter(critter: Any, direction: str | None = None) -> Any:
        if critter in room.characters_present:
            return None
        critter.room = room  # lo aggiunge a `characters_present`
        return room

    room.enter = enter
    return room


def link(a: Any, b: Any, d: Direction) -> None:
    a.exits[d] = NS(target_room=b, target_vnum=b.vnum, door_flag=DoorFlag.NONE, is_open=True)
    b.exits[d.opposite] = NS(target_room=a, target_vnum=a.vnum, door_flag=DoorFlag.NONE, is_open=True)


@pytest.fixture
def scene() -> Any:
    """Un arciere in `a`, un orco robusto in `b` (a nord), un mondo senza server."""
    a, b = street(1), street(2)
    link(a, b, Direction.NORTH)
    world = NS(room=lambda vnum: {1: a, 2: b}[vnum], mobs={}, ability_tables=load_ability_tables([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]))
    said: list[str] = []
    ch = Character(srv=world, name="Arciere", strength=16, hit_points_current=50, hit_points_max=50,
                   player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **kw: k, "send_message": said.append,
                                                  "tell": lambda s, *lines: said.extend(lines)})()))
    ch.room = a
    orc = Mob(srv=world, name="Orco", keywords="orco", is_mob=True, hit_points_current=500, hit_points_max=500)
    orc.room = b
    world.mobs[1] = orc
    return NS(a=a, b=b, ch=ch, orc=orc, said=said, world=world)


def test_load_vuole_il_proiettile_giusto_e_scarica_quello_vecchio(scene: Any) -> None:
    ch, said = scene.ch, scene.said
    ch.equipped[P.WIELD] = bow(ammo=1)
    bolt, first, second = arrow(ammo=2, keywords="dardo"), arrow(vnum=3), arrow(vnum=4)
    ch.inventory.extend([bolt, first, second])
    load_cmd(ch, "dardo")
    assert said[-1] == "fight.ranged.load.mismatch" and P.LOADED not in ch.equipped
    ch.wait_until = 0
    load_cmd(ch, "freccia")
    assert ch.equipped[P.LOADED] is first and first not in ch.inventory
    ch.wait_until = 0
    load_cmd(ch, "freccia")  # carica la seconda: la prima torna nello zaino
    assert ch.equipped[P.LOADED] is second and first in ch.inventory and "fight.ranged.load.unload" in said


def test_load_senza_arma_o_troppo_debole(scene: Any) -> None:
    ch, said = scene.ch, scene.said
    load_cmd(ch, "freccia")
    assert said[-1] == "fight.ranged.load.no_weapon"
    weak = bow()
    weak.proto.strength = 25  # type: ignore[attr-defined]
    ch.equipped[P.WIELD] = weak
    load_cmd(ch, "freccia")
    assert said[-1] == "fight.ranged.load.too_weak"


def test_fire_colpisce_in_una_stanza_vicina_e_il_mob_corre_verso_chi_ha_sparato(scene: Any, monkeypatch: Any) -> None:
    ch, orc, a, b, said = scene.ch, scene.orc, scene.a, scene.b, scene.said
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: hi)  # il 20 colpisce sempre, e l'1 su 100 non spezza mai
    ch.equipped[P.WIELD] = bow()
    ch.equipped[P.LOADED] = shot = arrow()
    fire_cmd(ch, "north", "at", "orco")
    assert orc.hit_points_current < 500 and P.LOADED not in ch.equipped
    assert shot in b.objects_present and ch.fighting is None  # chi spara non entra in combattimento
    assert orc.charging is ch and orc.charge_dir == int(Direction.SOUTH)  # il mob arrabbiato corre verso di lui
    assert "fight.ranged.hit_you" in said


def test_la_destrezza_del_bersaglio_pesa_come_in_mischia(scene: Any, monkeypatch: Any) -> None:
    """La CA va in decimi e la Destrezza (`dex_defensive`, anch'essa in decimi) si somma prima di dividere per 10, come in `hit_or_miss`."""
    orc = scene.orc
    orc.armor_class, orc.dexterity = 10, 20  # CA 100 e -40 dalla tabella: (100 - 40) / 10 = 6
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: 10)
    monkeypatch.setattr(ranged, "_range_thac", lambda *a: 15)  # 15 - 10 = 5 non supera 6: colpito (col vecchio calcolo, 10 - 40 = -30, mancato)
    assert ranged.range_hit(scene.ch, orc, 1, arrow(), Direction.NORTH, 10)


def test_fire_che_manca_va_oltre_e_il_proiettile_si_spezza(scene: Any, monkeypatch: Any) -> None:
    ch, orc, b, said = scene.ch, scene.orc, scene.b, scene.said
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: 1)  # il d20 fa 1: manca; il tiro per spezzarsi fa 1: si spezza
    ch.equipped[P.WIELD] = bow()
    ch.equipped[P.LOADED] = shot = arrow(breaks=100)
    fire_cmd(ch, "north", "orco")
    assert orc.hit_points_current == 500 and "fight.ranged.miss_you" in said
    assert shot not in b.objects_present and shot not in scene.a.objects_present  # volato oltre la parete e spezzato


def test_fire_rifiuta_senza_arma_caricata_bersaglio_assente_o_stanza_pacifica(scene: Any) -> None:
    ch, said, b = scene.ch, scene.said, scene.b
    fire_cmd(ch, "orco")
    assert said[-1] == "fight.ranged.fire.no_weapon"
    ch.equipped[P.WIELD] = bow()
    fire_cmd(ch)
    assert said[-1] == "fight.ranged.fire.usage"
    fire_cmd(ch, "xyzzy")
    assert said[-1] == "fight.ranged.fire.neither"
    fire_cmd(ch, "north", "drago")
    assert said[-1] == "fight.ranged.fire.nobody"
    fire_cmd(ch, "north", "orco")
    assert said[-1] == "fight.ranged.fire.not_loaded"
    ch.equipped[P.LOADED] = arrow()
    b.flags = ["PEACEFUL"]
    fire_cmd(ch, "north", "orco")
    assert said[-1] == "fight.ranged.peaceful" and P.LOADED in ch.equipped  # il proiettile resta caricato
    fire_cmd(ch, "arciere")
    assert said[-1] == "fight.ranged.fire.self"


def test_la_portata_cresce_con_la_forza_e_con_l_arco_e_cala_con_il_peso(scene: Any) -> None:
    ch = scene.ch  # Forza 16: ((16 - 3) // 8) + 2 = 3
    assert ranged.max_range(ch, arrow()) == 3
    ch.equipped[P.WIELD] = bow(bonus=5)
    assert ranged.max_range(ch, arrow()) == 8
    heavy = Object(GenericProto(vnum=9, object_type="TRASH", wear_flags=["TAKE", "THROW"], weight=30, **base()))
    assert ranged.max_range(ch, heavy) == 1  # 3 // (2 + 1)
    del ch.equipped[P.WIELD]
    ch.strength = 25
    assert ranged.max_range(ch, arrow()) == 5  # 25 // 8 + 2


def test_throw_un_arma_colpisce_per_il_triplo_e_un_oggetto_qualunque_vola_via(scene: Any, monkeypatch: Any) -> None:
    ch, orc, a, b, said = scene.ch, scene.orc, scene.a, scene.b, scene.said
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: hi)
    dagger = Object(WeaponProto(vnum=5, object_type="WEAPON", wear_flags=["TAKE", "THROW"], dice_count=1, die_size=1, weight=1,
                                **base(keywords="pugnale", short="un pugnale")))
    ch.inventory.append(dagger)
    throw_cmd(ch, "pugnale", "north", "orco")
    assert orc.hit_points_current == 500 - 3 and dagger in b.objects_present  # 1d1 per tre
    stone = Object(GenericProto(vnum=6, object_type="TRASH", wear_flags=["TAKE"], **base(keywords="sasso", short="un sasso")))
    ch.inventory.append(stone)
    ch.wait_until = 0
    throw_cmd(ch, "sasso", "north", "orco")
    assert said[-1] == "fight.ranged.throw.cannot" and stone in ch.inventory  # manca il flag THROW
    stone.proto.wear_flags.append("THROW")
    ch.wait_until = 0
    throw_cmd(ch, "sasso", "north", "orco")
    assert stone not in ch.inventory and stone in b.objects_present and orc.hit_points_current == 497  # nessun danno: vola e si ferma


def test_throw_rifiuta_i_casi_non_validi(scene: Any) -> None:
    ch, said, a = scene.ch, scene.said, scene.a
    throw_cmd(ch, "sasso")
    assert said[-1] == "fight.ranged.throw.usage"
    throw_cmd(ch, "sasso", "orco")
    assert said[-1] == "fight.ranged.throw.nothing"
    a.sector_type = SectorType.UNDERWATER
    throw_cmd(ch, "sasso", "orco")
    assert said[-1] == "fight.ranged.throw.underwater"
    a.sector_type = SectorType.FIELD
    light = [bow(), bow()]
    for item in light:
        item.overrides["weight"] = 1  # abbastanza leggeri da non essere "a due mani"
    ch.equipped[P.WIELD], ch.equipped[P.HOLD] = light
    throw_cmd(ch, "sasso", "orco")
    assert said[-1] == "fight.ranged.throw.two_hands"


def test_un_mob_arrabbiato_corre_e_poi_attacca(scene: Any, monkeypatch: Any) -> None:
    ch, orc, a, b = scene.ch, scene.orc, scene.a, scene.b
    orc.charging, orc.charge_dir = ch, int(Direction.SOUTH)
    attacks: list[tuple[Any, Any]] = []
    monkeypatch.setattr(combat, "hit", lambda attacker, victim, *a, **k: attacks.append((attacker, victim)))
    ranged.charge_tick(scene.world)
    assert orc.room is a and attacks == [(orc, ch)] and orc.charging is None  # ha attraversato l'uscita e ha attaccato


def test_un_mob_che_non_trova_la_strada_rinuncia(scene: Any) -> None:
    ch, orc, b = scene.ch, scene.orc, scene.b
    del b.exits[Direction.SOUTH]  # niente uscita a sud: la strada e' finita
    ch.room = scene.a
    orc.charging, orc.charge_dir = ch, int(Direction.SOUTH)
    ranged.charge_tick(scene.world)
    assert orc.charging is None and orc.room is b


def test_il_proiettile_incoccato_si_salva_e_si_ricarica(scene: Any) -> None:
    ch = scene.ch
    ch.equipped[P.WIELD] = bow()
    ch.equipped[P.LOADED] = arrow()
    data = ch.inventory_to_json()
    worn = {e["worn"]: e["vnum"] for e in data if e.get("worn")}
    assert worn == {"WIELD": 1, "LOADED": 2} and P["LOADED"] is P.LOADED


def test_fire_si_puo_in_combattimento_shoot_no(scene: Any) -> None:
    ch, said = scene.ch, scene.said
    ch.equipped[P.WIELD] = bow()
    ch.position = Position.FIGHTING
    shoot_cmd(ch, "north", "orco")
    assert said and said[-1] != "fight.ranged.fire.not_loaded"  # bloccato dalla posizione minima
    said.clear()
    fire_cmd(ch, "north", "orco")
    assert said[-1] == "fight.ranged.fire.not_loaded"  # arriva a controllare il proiettile
    ch.position = Position.SLEEPING
    said.clear()
    fire_cmd(ch, "north", "orco")
    assert "fight.ranged.fire.not_loaded" not in said


def test_chi_e_nelle_stanze_attraversate_vede_passare_il_proiettile(scene: Any, monkeypatch: Any) -> None:
    """Un proiettile che manca vola oltre: chi sta nella stanza di mezzo sente passare l'oggetto, nell'ultima cade a terra."""
    a, b, ch = scene.a, scene.b, scene.ch
    c = street(3)
    link(b, c, Direction.NORTH)
    scene.world.room = lambda vnum: {1: a, 2: b, 3: c}[vnum]
    heard: list[tuple[Any, str]] = []
    for room in (a, b, c):
        room.echo = lambda key, exclude=(), room=room, **kw: heard.append((room.vnum, key))
    b.characters_present.remove(scene.orc)
    scene.orc.room = c  # il bersaglio e' due stanze a nord
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: 1)
    ch.equipped[P.WIELD] = bow()
    ch.equipped[P.LOADED] = shot = arrow()
    fire_cmd(ch, "north", "orco")
    assert (2, "fight.ranged.flies_by") in heard and (3, "fight.ranged.wall_far.drop") in heard  # oltre l'ultima stanza c'e' una parete
    assert shot in c.objects_present


def test_un_tiro_da_una_stanza_pacifica_fa_odiare_chi_ha_sparato(scene: Any, monkeypatch: Any) -> None:
    """Tiro a segno: l'odio viene prima del danno, che da una stanza `PEACEFUL` non ferisce; il mob
    odia chi ha sparato anche se non lo vede arrivare (qui e' gia' in corsa verso un altro)."""
    ch, orc, a = scene.ch, scene.orc, scene.a
    monkeypatch.setattr(ranged, "randint", lambda lo, hi: hi)
    a.flags = ["PEACEFUL"]
    orc.charging = scene.world  # gia' arrabbiato: `_reaction` non lo tocca
    orc.hated = []
    ch.equipped[P.WIELD] = bow()
    ch.equipped[P.LOADED] = arrow()
    fire_cmd(ch, "north", "orco")
    assert orc.hit_points_current == 500 and orc.hated == [ch]
