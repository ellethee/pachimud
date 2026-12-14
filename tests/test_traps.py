"""Trappole, danno agli oggetti, veleno, sonno e immortalita'."""

from typing import Any, cast

import pytest
from trap_helpers import _as_player, _take_setup, _trap


def test_traps_fire_when_taking_the_object_or_from_a_container_and_run_out(make_object, monkeypatch) -> None:
    from pachimud.command.actions_objects import take_cmd

    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 1)  # il tiro salvezza fallisce

    c, room, bag, sword, said = _take_setup(make_object)
    c.hit_points_current = 100
    trap = _trap(make_object)
    room.objects_present[:] = [trap]
    take_cmd(c, "trappola")  # type: ignore[call-arg]
    assert c.hit_points_current == 94 and trap.charges == 1 and not c.inventory  # 3 * livello, presa annullata
    assert "trap.noise" in said and "trap.hit_me.pierce" in said
    take_cmd(c, "trappola")  # type: ignore[call-arg]
    take_cmd(c, "trappola")  # type: ignore[call-arg]  # cariche finite: si prende
    assert c.hit_points_current == 88 and c.inventory == [trap]
    # nel contenitore: scatta chi prende qualcosa da li'
    c.inventory.clear()
    bag.contents[:] = [sword, _trap(make_object, vnum=31)]
    room.objects_present[:] = [bag]
    take_cmd(c, "spada", "sacco")  # type: ignore[call-arg]
    assert c.hit_points_current == 82 and not c.inventory


def test_get_all_fires_any_armed_trap_and_move_traps_stop_the_step_and_sleep_poison_work(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.trap import check_move

    c, room, bag, sword, said = _take_setup(make_object)
    c.hit_points_current = 100
    quiet = _trap(make_object, triggers=[], damage="sleep")  # senza OBJECT: scatta solo con `get all`
    room.objects_present[:] = [quiet]
    take_cmd(c, "trappola")  # type: ignore[call-arg]
    assert quiet.charges == 2 and c.inventory == [quiet]
    c.inventory.clear()
    room.objects_present[:] = [quiet]
    take_cmd(c, "all")  # type: ignore[call-arg]
    assert quiet.charges == 1 and "trap.sleep_me" in said and c.is_sleeping and not c.inventory
    c.is_sleeping = False
    mover = _trap(make_object, vnum=32, triggers=["MOVE", "EAST"], damage="pierce")
    room.objects_present[:] = [mover]
    assert not check_move(c, "north") and check_move(c, "east") and mover.charges == 1


def test_saving_throw_sanctuary_sleep_affect_and_poison_immunity(make_object, monkeypatch) -> None:
    from pachimud.character.character import Character
    from pachimud.character.classes.base_class import BaseClass
    from pachimud.character.race.base_race import BaseRace
    from pachimud.character.race.enums import AffectedByFlags, ResistanceFlags
    from pachimud.character.saving import saves_spell
    from pachimud.command.position import wake_cmd
    from pachimud.object.trap import trigger

    mage = BaseClass(class_id="mage", saving_throws={"spell": [20] * 51, "petri": [5] * 51})
    ch = Character(name="Bo", class_levels={"mage": 10}, hit_points_current=100)
    ch.class_defs = {"mage": mage}
    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 15)
    assert saves_spell(ch, "petri") and not saves_spell(ch, "spell")  # si salva se il tiro (d20) supera il suo valore
    ch.class_levels = {"mage": 51}
    assert saves_spell(ch, "spell")  # un immortale salva sempre

    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 1)  # nessuno si salva
    c, room, bag, sword, said = _take_setup(make_object)
    c.hit_points_current = 100
    c.race = BaseRace(affected_by=AffectedByFlags.SANCTUARY, immunity=ResistanceFlags.POISON)  # type: ignore[attr-defined]
    trigger(c, _trap(make_object, level=2))  # pierce: 3 * 2 = 6, santuario: 3
    assert c.hit_points_current == 97
    trigger(c, _trap(make_object, damage="poison"))
    assert said[-1] == "trap.poison_immune"
    trigger(c, _trap(make_object, damage="sleep"))
    assert c.is_sleeping and c.affects["SLEEP"] == 12
    wake_cmd(c)  # type: ignore[call-arg]
    assert c.is_sleeping and said[-1] == "commands.position.wake.player.cant_wake"


def test_sleep_affect_expires_and_wakes_a_mob_in_the_ticker(make_object) -> None:
    import asyncio
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.object.trap import SLEEP_TICKS
    from pachimud.server.tick import Ticker

    mob = Creature(name="orco")
    mob.is_sleeping = True
    mob.affects["SLEEP"] = SLEEP_TICKS
    ticker = Ticker.__new__(Ticker)
    ticker.server = NS(mobs={1: mob}, pcs={}, linkdead={}, zone_manager=NS(rooms={}))  # type: ignore[attr-defined]
    for _ in range(SLEEP_TICKS - 1):
        asyncio.run(ticker.tick_characters())
    assert mob.is_sleeping and "SLEEP" in mob.affects
    asyncio.run(ticker.tick_characters())
    assert mob.is_awake and not mob.affects


def test_poison_takes_strength_and_gives_it_back_for_players_and_mobs(make_object, monkeypatch) -> None:
    from pachimud.character.creature import Creature
    from pachimud.character.regen import tick_character, tick_mob
    from pachimud.object.trap import trigger

    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 1)
    c, room, bag, sword, said = _take_setup(make_object)
    c = _as_player(c, room, hit_points_current=100, strength=14)
    poison = _trap(make_object, damage="poison", level=1, charges=3)  # 2 tick
    trigger(c, poison)
    trigger(c, poison)  # gia' avvelenato: l'effetto si unisce: somma durata e forza persa
    assert c.strength == 10 and c.poison_ticks == 4
    for _ in range(4):
        tick_character(c)
    assert c.poison_ticks == 0 and c.strength == 14 and c.poison_strength == 0

    mob = Creature(name="orco", strength=10, hit_points_current=50)
    mob.srv, mob.current_room_vnum = c.srv, 1
    trigger(mob, _trap(make_object, damage="poison", level=1))
    assert mob.strength == 8 and mob.affects["POISON"] == 2
    tick_mob(mob)
    tick_mob(mob)
    assert not mob.affects and mob.strength == 10 and mob.hit_points_current == 46


def test_nohassle_and_immortal_mobs_skip_traps(make_object) -> None:
    from pachimud.command.actions_objects import take_cmd
    from pachimud.object.trap import trigger

    c, room, bag, sword, said = _take_setup(make_object)
    c = _as_player(c, room, hit_points_current=100, level=51)
    trap = _trap(make_object)
    room.objects_present[:] = [trap]
    c.preferences.append("nohassle")
    take_cmd(c, "trappola")  # type: ignore[call-arg]
    assert trap.charges == 2 and c.inventory == [trap]  # niente scatto: si prende
    c.level = 50  # declassato: nohassle non vale piu' e l'immortalita' nemmeno
    trigger(c, _trap(make_object, vnum=31))
    assert c.hit_points_current < 100  # senza nohassle scatta
    mob = _take_setup(make_object)[0]
    mob.flags, mob.hit_points_current = ["IMMORTAL"], 100  # type: ignore[attr-defined]
    mob.srv, mob.current_room_vnum = c.srv, 1
    said.clear()
    trigger(mob, _trap(make_object, vnum=32))
    assert mob.hit_points_current == 100 and "trap.hit_me" not in said


def test_trap_damage_ruins_and_destroys_equipment(make_object, monkeypatch) -> None:
    from pachimud.object.damage import SCRAP_VNUM, damage_stuff
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto, WeaponProto

    monkeypatch.setattr("pachimud.object.damage.random.randint", lambda a, b: a)  # tiro 1: l'oggetto non si salva
    c, room, bag, sword, said = _take_setup(make_object)
    armor = Object(ArmorProto(vnum=40, keywords="cotta", short_description="una cotta", long_description="x",
                              object_type="ARMOR", armor_class=1))
    c.equipped[ObjectWearPosition.BODY] = armor
    damage_stuff(c, "pierce", 99)  # il perforante non rovina nulla
    assert armor.overrides == {}
    damage_stuff(c, "fire", 99)  # ogni tiro fallisce: tanti punti persi quanti il massimo, quindi distrutta
    assert not c.equipped and room.objects_present[-1].vnum == SCRAP_VNUM
    assert "trap.scrap_me" in said
    from pachimud.object.damage import SCRAP_TICKS, decay_scraps

    for _ in range(SCRAP_TICKS):
        decay_scraps(room)  # type: ignore[arg-type]
    assert all(o.vnum != SCRAP_VNUM for o in room.objects_present)  # i resti marciscono
    blade = Object(WeaponProto(vnum=41, keywords="lama", short_description="una lama", long_description="x",
                               object_type="WEAPON", die_size=4))
    c.inventory.append(blade)
    monkeypatch.setattr("pachimud.object.damage.item_save", lambda o, d: True)  # tutto resiste
    damage_stuff(c, "fire", 99)
    assert c.inventory == [blade] and blade.overrides == {}


def test_affects_are_saved_with_the_character() -> None:
    from pachimud.character.character import _PERSISTED_COLLECTIONS
    from pachimud.character.models import PlayerCharacter

    assert "affects" in _PERSISTED_COLLECTIONS and hasattr(PlayerCharacter, "affects")


def test_death_cures_poison_and_sleep_and_gives_strength_back(make_object, monkeypatch) -> None:
    from pachimud.character.regen import tick_character

    c, room, bag, sword, said = _take_setup(make_object)
    c = _as_player(c, room, hit_points_current=2, strength=12, poison_ticks=1, poison_strength=2)
    c.affects["SLEEP"] = 5
    c.srv.start_room = 1  # type: ignore[attr-defined]
    c.srv.room = lambda vnum: room  # type: ignore[attr-defined]
    c.move_to_room = lambda vnum: None  # type: ignore[method-assign]
    tick_character(c)  # l'ultimo tick di veleno uccide: la forza e' gia' tornata
    assert c.poison_ticks == 0 and c.strength == 14 and c.affects == {}
    c.poison_ticks, c.poison_strength, c.hit_points_current = 5, 2, 1
    tick_character(c)  # muore a meta' veleno: la morte lo cura e restituisce la forza
    assert c.poison_ticks == 0 and c.strength == 16


def test_dead_mob_leaves_the_mob_list_and_is_not_ticked(make_object) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.regen import tick_mob
    from pachimud.mob.mob import Mob

    c, room, *_ = _take_setup(make_object)
    mob = Mob(hit_points_current=1, instance_id=9)
    mob.srv, mob.current_room_vnum = c.srv, 1
    c.srv.mob_manager = NS(mobs={9: mob})  # type: ignore[attr-defined]
    room.characters_present.append(mob)
    mob.affects["POISON"] = 3
    tick_mob(mob)  # il danno lo uccide
    assert mob.is_dead and 9 not in c.srv.mob_manager.mobs  # type: ignore[attr-defined]
    tick_mob(mob)  # un morto non si tocca piu'
    assert mob.hit_points_current == 0


@pytest.mark.parametrize(
    ("kind", "amount", "ruins"), [("blunt", 10, False), ("blunt", 11, True), ("slash", 30, False), ("slash", 31, True)]
)
def test_physical_damage_thresholds(make_object, monkeypatch, kind, amount, ruins) -> None:
    from pachimud.object.damage import damage_stuff
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto

    monkeypatch.setattr("pachimud.object.damage.random.choice", lambda seq: ObjectWearPosition.BODY)
    monkeypatch.setattr("pachimud.object.damage.item_save", lambda o, d: False)  # nessuna resistenza
    c, room, *_ = _take_setup(make_object)
    armor = Object(ArmorProto(vnum=40, keywords="cotta", short_description="una cotta", long_description="x",
                              object_type="ARMOR", armor_class=1))
    c.equipped[ObjectWearPosition.BODY] = armor
    damage_stuff(c, kind, amount)
    assert (ObjectWearPosition.BODY not in c.equipped) is ruins


def test_item_save_flags_and_armor_wear_cap(make_object, monkeypatch) -> None:
    from pachimud.object.damage import FIRE, _wear, item_save
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto

    def armor(*flags: str) -> Object:
        return Object(ArmorProto(vnum=40, keywords="cotta", short_description="una cotta", long_description="x",
                                 object_type="ARMOR", extra_flags=list(flags)))

    monkeypatch.setattr("pachimud.object.damage.random.randint", lambda a, b: b)  # d20 = 20, percentuale = 100
    assert item_save(armor(), FIRE) and not item_save(armor("BRITTLE"), FIRE) and item_save(armor("IMMUNE"), FIRE)
    monkeypatch.setattr("pachimud.object.damage.random.randint", lambda a, b: 1)
    assert not item_save(armor(), FIRE) and not item_save(armor("RESISTANT"), FIRE)
    assert _wear(armor(), FIRE) == 76  # un oggetto che non si salva mai perde al piu' 75 punti, poi si ferma


def test_scraps_rot_after_their_ticks(make_object, monkeypatch) -> None:
    from pachimud.object.damage import SCRAP_TICKS, SCRAP_VNUM, damage_stuff, decay_all
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto

    monkeypatch.setattr("pachimud.object.damage.item_save", lambda o, d: False)
    c, room, *_ = _take_setup(make_object)
    c.equipped[ObjectWearPosition.BODY] = Object(
        ArmorProto(vnum=40, keywords="cotta", short_description="una cotta", long_description="x", object_type="ARMOR")
    )
    damage_stuff(c, "fire", 99)
    assert any(o.vnum == SCRAP_VNUM for o in room.objects_present)
    for _ in range(SCRAP_TICKS):
        decay_all([cast(Any, room)], [])
    assert all(o.vnum != SCRAP_VNUM for o in room.objects_present)


def test_a_corpse_rots_even_when_carried_or_inside_a_container(make_object) -> None:
    from pachimud.object.damage import decay_all
    from pachimud.object.object import make_corpse_object

    c, room, *_ = _take_setup(make_object)
    bag, carried, nested, loot = (make_corpse_object(n, n, t) for n, t in (("sacco", 9), ("topo", 1), ("ratto", 1), ("osso", 9)))
    cast(Any, bag.proto).corpse = False  # un contenitore qualunque
    bag.state.clear()
    carried.contents.append(loot)
    bag.contents.append(nested)
    c.inventory[:] = [carried, bag]
    room.objects_present[:] = []
    decay_all([], [c])
    assert c.inventory == [bag] and bag.contents == [] and room.objects_present == [loot]


def test_poison_does_not_hurt_immortals(make_object) -> None:
    from pachimud.character.creature import Creature
    from pachimud.character.regen import tick_character, tick_mob

    c, room, bag, sword, said = _take_setup(make_object)
    admin = _as_player(c, room, hit_points_current=20, level=51)
    admin.poison_ticks = 3
    tick_character(admin)
    assert admin.hit_points_current == 20 and admin.poison_ticks == 2
    mob = Creature(name="spirito", strength=10, hit_points_current=20)
    mob.flags = ["IMMORTAL"]  # type: ignore[attr-defined]
    mob.affects["POISON"] = 2
    tick_mob(mob)
    assert mob.hit_points_current == 20


def test_teleport_filters_rooms_and_death_room_kills(make_object, monkeypatch) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.object.trap import trigger

    monkeypatch.setattr("pachimud.object.trap.saves_spell", lambda *a: False)
    moved: list[int] = []
    died: list[bool] = []
    monkeypatch.setattr(Creature, "move_to_room", lambda self, vnum, *a: moved.append(vnum))
    monkeypatch.setattr(Creature, "die", lambda self: died.append(True))
    c, room, bag, sword, said = _take_setup(make_object)
    tele = _trap(make_object, damage="teleport", level=1, charges=9)

    def world(*rooms: tuple[int, list[str], bool]) -> None:
        c.srv.rooms = {v: NS(vnum=v, flags=f, is_void=void) for v, f, void in rooms}  # type: ignore[union-attr]

    world((5, ["PRIVATE"], False), (6, ["tunnel"], False), (7, [], True))  # nessuna valida
    trigger(c, tele)
    assert said[-1] == "trap.teleport_fail" and not moved
    world((5, ["PRIVATE"], False), (8, [], False))
    trigger(c, tele)
    assert moved == [8] and not died
    world((9, ["DEATH"], False))
    trigger(c, tele)
    assert moved == [8, 9] and not died  # la stanza DEATH uccide in `move_to_room` (`apply_entry_rules`)


def test_login_stands_up_and_ends_residual_sleep() -> None:
    from pachimud.character.character import Character
    from pachimud.character.enums import Position

    c = Character(name="Bo", position=Position.SLEEPING, affects={"SLEEP": 11, "POISON": 2})
    c.reset_for_login()
    assert c.position == Position.STANDING and c.affects == {"POISON": 2}


def test_reload_zone_survives_a_dead_mob(cfg_path) -> None:
    from pathlib import Path

    from pachimud.server.pachimud_server import PachimudServer

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    mob = next(iter(zone.mobs.values()))
    srv.mob_manager.mobs.pop(mob.instance_id)  # come `die()`: il mob e' fuori dall'elenco ma ancora nella zona
    zm.reload_zone(zone)
    assert all(m.instance_id in srv.mob_manager.mobs for m in zone.mobs.values())


def test_scraps_can_be_taken_and_survive_save_and_load() -> None:
    from pachimud.object.object import Object, make_scrap_pile

    scrap = make_scrap_pile("una spada", 7)
    assert scrap.can_take
    back = Object.from_json(scrap.to_json(), lambda vnum: (_ for _ in ()).throw(ValueError(vnum)))
    assert back.short_description == "i pezzi di una spada" and back.state == {"decay": 7} and back.can_take


@pytest.mark.parametrize(
    ("enable", "saved"), [(False, True), (True, False), (["cleric"], False), (["mage"], True)]
)
def test_mob_saving_table_is_optional_per_class(monkeypatch, enable, saved) -> None:
    from types import SimpleNamespace as NS

    from pachimud.character.creature import Creature
    from pachimud.character.saving import saves_spell

    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 10)
    cleric = NS(saving_throws={"para": [11, 10, 10]})  # oltre l'ultimo livello vale 10
    mob = Creature(name="orco", class_id="cleric", level=20)  # livello 20: la base del mob e' 2
    mob.srv = NS(cfg=NS(mob_saving_throws=NS(enable=enable)), class_manager=NS(classes={"cleric": cleric}))  # type: ignore[assignment]
    assert saves_spell(mob, "para") is saved  # senza tabella: 2 < 10 si salva; con tabella: 2 + 10 < 10 no


def test_mob_saving_base_is_20_minus_level(monkeypatch) -> None:
    """Un mob parte da `MAX(20 - livello, 2)`: un mob di livello 3 si salva solo con un d20 sopra 17."""
    from pachimud.character.creature import Creature
    from pachimud.character.saving import saves_spell

    mob = Creature(name="marinaio", level=3)
    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 17)
    assert saves_spell(mob, "para") is False
    monkeypatch.setattr("pachimud.character.saving.random.randint", lambda a, b: 18)
    assert saves_spell(mob, "para") is True


def test_remove_trap_disarma_o_fa_scattare(make_object, monkeypatch) -> None:
    from pachimud.command.class_skills import disarm_cmd
    from pachimud.object.trap import remove_trap

    c, room, _bag, _sword, said = _take_setup(make_object)
    c = _as_player(c, room, hit_points_current=100, hit_points_max=100)
    trap = _trap(make_object)
    room.objects_present[:] = [trap]
    disarm_cmd(c, "trappola")
    assert "skill:disarm.errors.who" in said and trap.charges == 2  # senza l'abilita' `remove_trap`
    c.skill_percentages = {"remove_trap": 100}
    monkeypatch.setattr("pachimud.object.trap.randint", lambda a, b: 50)  # `trap` importa `randint` direttamente
    disarm_cmd(c, "trappola")
    assert trap.charges == 0 and "skill:remove_trap.player.done" in said
    assert remove_trap(c, trap) is False and "skill:remove_trap.errors.sprung" in said
    armed = _trap(make_object, vnum=33)
    c.skill_percentages = {"remove_trap": 1}  # 50 >= 1: fallisce e la trappola scatta
    assert remove_trap(c, armed) and "skill:remove_trap.player.fail" in said and armed.charges == 1
