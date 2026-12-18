"""conjure elemental, golem, animate dead, servitori, portal, succor, astral walk e il terremoto di zona."""

import pytest
from fakes import NS
from typing import Any

from pachimud.character.ability_tables import AbilityTables
from pachimud.character.character import Character
from pachimud.config.balance import balance
from pachimud.command.movement import enter
from pachimud.mob.mob import Mob
from pachimud.object.damage import decay_scraps
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import RECALL_SCROLL_VNUM, Object, make_corpse_object
from pachimud.object.schema.loader_object import ArmorProto, GenericProto
from pachimud.skill.effects import run_effects, run_object_effects
from pachimud.skill.handlers import CAST_WORD, run_handler
from pachimud.zone.room.room import VOID_ROOM
from test_travel_summoning import _setup, spell


def _mobs(world: Any) -> list[Mob]:
    made: list[Mob] = []

    def new(vnum: int) -> Mob:
        m = Mob(srv=world, name="mob", keywords="mob", is_mob=True, hit_points_current=5, hit_points_max=5, vnum=vnum,
                instance_id=len(made) + 1, attacks=1)
        made.append(m)
        return m

    world.mob_manager = NS(get_new_instance=new)
    world.ability_tables = AbilityTables(chr_followers=[5])
    return made


def _armor(vnum: int, wear: str, ac: int) -> Object:
    proto = ArmorProto(vnum=vnum, object_type="ARMOR", keywords="armor", short_description="un pezzo", long_description="x", armor_class=ac,
                       wear_flags=["TAKE", wear])
    return Object(proto)


def test_servitore_all_aperto_con_attesa_di_24_ore(fake_world: Any) -> None:
    world, here, _, pg = _setup(fake_world)
    made = _mobs(world)
    here.sector_type = 0  # INSIDE: non e' all'aperto
    run_effects(spell("fire_servant"), pg, pg, 36)
    assert not made and "FIRE_SERVANT" not in pg.affects
    here.sector_type = 2
    run_effects(spell("fire_servant"), pg, pg, 36)
    assert [m.vnum for m in made] == [40] and made[0].following is pg and made[0].is_affected("CHARM")
    run_effects(spell("fire_servant"), pg, pg, 36)  # una volta ogni 24 ore
    assert len(made) == 1


def test_conjure_elemental_vuole_la_pietra_giusta(fake_world: Any) -> None:
    world, here, _, pg = _setup(fake_world)
    made = _mobs(world)
    skill = spell("conjure_elemental")
    stone = Object(GenericProto(vnum=5233, keywords="stone", short_description="una pietra rossa", long_description="x",
                                object_type="TRASH", wear_flags=["TAKE", "HOLD"]))
    for word, held in (("fire", None), ("lava", stone), ("water", stone)):  # niente in mano, tipo sconosciuto, pietra sbagliata
        pg.equipped = {P.HOLD: held} if held else {}
        token = CAST_WORD.set(word)
        run_handler(skill, pg, pg, 20)
        CAST_WORD.reset(token)
    assert not made and pg.inventory == [stone]  # la pietra sbagliata e' tornata nello zaino
    pg.equipped, pg.inventory = {P.HOLD: stone}, []
    token = CAST_WORD.set("fire")
    run_handler(skill, pg, pg, 20)
    CAST_WORD.reset(token)
    assert [m.vnum for m in made] == [10] and made[0].following is pg and not pg.inventory and not pg.equipped


def test_golem_dai_sei_pezzi_di_armatura(fake_world: Any) -> None:
    world, here, _, pg = _setup(fake_world)
    made = _mobs(world)
    pieces = [_armor(i, w, 6) for i, w in enumerate(("HEAD", "FEET", "BODY", "LEGS", "ARMS", "HANDS"))]
    here.objects_present.extend(pieces[:5])
    run_handler(spell("golem"), pg, pg, 30)
    assert not made and len(here.objects_present) == 5  # ne manca uno
    here.objects_present.append(pieces[5])
    run_handler(spell("golem"), pg, pg, 30)
    golem = made[0]
    assert golem.vnum == 38 and not here.objects_present and golem.following is pg
    assert golem.affect_mods["golem"] == {"ac": -(6 + 6 + 18 + 12 + 12 + 6)} and golem.level == 10


def test_animate_dead_trasforma_il_cadavere_in_uno_zombie(fake_world: Any) -> None:
    world, here, _, pg = _setup(fake_world)
    made = _mobs(world)
    loot = Object(GenericProto(vnum=7, keywords="x", short_description="un anello", long_description="x", object_type="TRASH"))
    corpse = make_corpse_object("un orco", "orco", 10)
    corpse.contents.append(loot)
    rock = Object(GenericProto(vnum=8, keywords="sasso", short_description="un sasso", long_description="x", object_type="TRASH"))
    here.objects_present.extend([rock, corpse])
    run_object_effects(spell("animate_dead"), pg, rock, 30)
    assert not made and corpse in here.objects_present  # non e' un cadavere
    run_object_effects(spell("animate_dead"), pg, corpse, 30)
    zombie = made[0]
    assert zombie.vnum == 100 and corpse not in here.objects_present and zombie.inventory == [loot]
    assert zombie.race_id == "zombie" and zombie.following is pg and zombie.hit_points_current == zombie.hit_points_max // 2


def test_portale_si_entra_e_svanisce(fake_world: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    friend = Character(srv=world, name="Amico", level=5, hit_points_current=10, hit_points_max=10)
    friend.room = there
    run_handler(spell("portal"), pg, friend, 30)
    gate = here.objects_present[0]
    assert gate.state == {"decay": 6, "portal_to": 2, "room": there.name}
    enter(pg, "portal")
    assert pg.room is there
    for _ in range(6):
        decay_scraps(here)
    assert not here.objects_present
    here.flags = ["NO_SUMMON"]
    run_handler(spell("portal"), pg, friend, 30)
    assert not here.objects_present  # magia antica


def test_succor_da_una_pergamena_di_ritorno(fake_world: Any) -> None:
    world, here, there, pg = _setup(fake_world)
    run_handler(spell("succor"), pg, pg, 30)
    scroll = pg.inventory[0]
    assert scroll.vnum == RECALL_SCROLL_VNUM and getattr(scroll.proto, "spells", None) == ["word_of_recall"] and Object.from_json(scroll.to_json(), lambda v: (_ for _ in ()).throw(ValueError(v))).vnum == scroll.vnum


def test_astral_walk_porta_il_gruppo_nel_piano_astrale(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """L'ingresso del piano astrale e' `balance.zone.astral_entrance`: senza (il valore di serie) la magia non arriva."""
    world, here, there, pg = _setup(fake_world)
    pg2 = Character(srv=world, name="Compagno", level=5, hit_points_current=10, hit_points_max=10)
    pg2.room = here
    astral = NS(vnum=2701, is_void=False, flags=[], characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    astral.enter = lambda critter, direction=None: setattr(critter, "room", astral) or astral
    world.room = lambda vnum: {1: here, 2: there, 2701: astral}.get(vnum, VOID_ROOM)
    pg.grouped = pg2.grouped = True
    pg.followers.append(pg2)
    run_handler(spell("astral_walk"), pg, pg, 30)
    assert pg.room is here  # nessun piano astrale configurato
    monkeypatch.setattr(balance.zone, "astral_entrance", 2701)
    pg2.following = pg
    here.flags = ["NO_ASTRAL"]
    run_handler(spell("astral_walk"), pg, pg, 30)
    assert pg.room is here
    here.flags = []
    run_handler(spell("astral_walk"), pg, pg, 30)
    assert pg.room is astral and pg2.room is astral
