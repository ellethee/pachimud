"""Regressioni dei difetti D3, D4, D5, D11, D14, D15, D16, D19 dell'audit 2026-11-30."""

from pathlib import Path

from pachimud.character.character import Character


def test_d3_die_reverts_affect_mods() -> None:
    """La morte annulla i bonus degli effetti (niente Forza in piu', niente affect_mods salvati); gli `eq:` restano."""
    from pachimud.skill.effects import apply_affect

    ch = Character(name="pg", strength=12, hit_points_current=30, hit_points_max=30)
    apply_affect(ch, "TITAN", 24, {"strength": 7, "ac": -5})
    ch.affect_mods["eq:WIELD"] = {"strength": 1}
    ch.die()
    assert ch.strength == 12 and ch.affects == {} and list(ch.affect_mods) == ["eq:WIELD"]


def test_d16_retire_linkdead_stops_fights() -> None:
    import asyncio

    from test_mob_alive import mob, player, world as world_fixture
    from pachimud.server.pachimud_server import PachimudServer

    world = world_fixture.__wrapped__()  # type: ignore[attr-defined]
    pg = player(world, 1, name="Fantasma")
    orc = mob(world, 1)
    orc.fighting, pg.fighting = pg, orc
    world.srv.linkdead = {"Fantasma": (pg, 0.0)}

    async def no_save() -> bool:
        return False

    pg.save_if_dirty = no_save  # type: ignore[method-assign]
    asyncio.run(PachimudServer.retire_linkdead(world.srv, "Fantasma"))  # type: ignore[arg-type]
    assert orc.fighting is None and pg.fighting is None and not world.srv.linkdead


def test_d14_followers_pay_movement_and_pet_kill_rewards_group(monkeypatch) -> None:  # noqa: ANN001
    from test_mob_alive import mob, player, world as world_fixture

    world = world_fixture.__wrapped__()  # type: ignore[attr-defined]  # la fixture: tre stanze in fila, verso nord
    leader = player(world, 1, name="Capo", move_current=50, move_max=50)
    weary = player(world, 1, name="Stanco", move_current=0, move_max=50)
    fit = player(world, 1, name="Fresco", move_current=50, move_max=50)
    for p in (leader, weary, fit):
        p.running = True  # niente `show_room` del client finto
    for f in (weary, fit):
        f.following = leader
        leader.followers.append(f)
    leader.move_to_room(2, "north")
    assert fit.room is world.rooms[2] and fit.move_current < 50  # paga il passo
    assert weary.room is world.rooms[1]  # senza fiato resta dov'e'

    from pachimud.character import leveling
    from pachimud.fight.combat import reward

    got: dict[str, int] = {}
    monkeypatch.setattr(leveling, "gain_exp", lambda m, exp: got.__setitem__(m.name, exp))
    pet = mob(world, 1, name="Cane", affects={"CHARM": 5}, grouped=True)
    hero = player(world, 1, name="Eroe", level=10, class_levels={"warrior": 10}, grouped=True)
    pet.following, hero.followers = hero, [pet]
    victim = mob(world, 1, name="Preda", experience=1000)
    reward(pet, victim)
    assert got.get("Eroe", 0) > 0
    got.clear()
    reward(mob(world, 1, name="Solo"), victim)  # un mob senza gruppo non guadagna
    assert got == {}


def test_d19_death_room_kills_entrant(fake_world, monkeypatch) -> None:  # noqa: ANN001
    world, here, there = fake_world
    here.flags, there.flags = ["DEATH"], []
    world.rooms = {1: here, 2: there}
    died: list[str] = []
    monkeypatch.setattr(Character, "die", lambda self, killer=None: died.append(self.name))
    pg = Character(srv=world, name="Incauto", hit_points_current=10, hit_points_max=10)
    pg.room = there
    pg.move_to_room(1, "north")
    assert died == ["Incauto"]


def test_d19_adopt_refused_removes_the_summoned_mob(fake_world, monkeypatch) -> None:  # noqa: ANN001
    from pachimud.mob.mob import Mob
    from pachimud.skill import summoning

    world, here, _ = fake_world
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    pg = Character(srv=world, name="Druido", hit_points_current=10, hit_points_max=10)
    pg.room = here
    mob = Mob(srv=world, name="orso", is_mob=True)
    mob.room = here
    monkeypatch.setattr(summoning, "too_many_followers", lambda c: True)
    assert summoning.adopt("x", pg, mob, 5) is False
    assert all(c is not mob for c in here.characters_present) and mob.room.is_void


def test_d19_web_keeps_move_max_above_zero(fake_world, monkeypatch) -> None:  # noqa: ANN001
    from test_advanced_spells import spell, two

    from pachimud.skill import advanced_spells as cs

    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    b.move_max = b.move_current = 30
    cs.web(spell("web"), a, b, 10)
    cs.web(spell("web"), a, b, 10)
    assert b.move_max == 1


def test_d19_mob_inventory_respects_max_existing(monkeypatch, cfg_path: Path) -> None:  # noqa: ANN001
    from pachimud.server.pachimud_server import PachimudServer
    from pachimud.zone.zone import ZoneResetMob, ZoneResetObjectInventory

    srv = PachimudServer(cfg_path)
    zm = srv.zone_manager
    zm.load_zone_by_room(400045)
    zone = next(z for z in zm.zones.values() if 400045 in z.rooms)
    mob_vnum = next(iter(zone.mobs.values())).vnum
    zone.resets.mobs[:] = [ZoneResetMob(mob_vnum=mob_vnum, max_existing=5, room_vnum=400045, room_limit=0,
                                        inventory=[ZoneResetObjectInventory(obj_vnum=400010, max_existing=1)])]
    zone.resets.objects[:] = []
    monkeypatch.setattr(type(zm), "load_zone_resets", lambda self, z: None)
    before = sum(1 for o in zm._objects_in_world() if o.vnum == 400010)
    for _ in range(3):
        zm.reset_zone(zone)
    after = sum(1 for o in zm._objects_in_world() if o.vnum == 400010)
    assert after <= max(before, 1)


def test_d19_quest_counts_adventurer_once_and_remove_unequips(monkeypatch) -> None:  # noqa: ANN001
    from pachimud import objectives
    from pachimud.character import equipment
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.quest import state
    from pachimud.quest.registry import QuestBook
    from pachimud.quest.schema import LoaderQuestsFile
    from test_mob_alive import player, world as world_fixture

    world = world_fixture.__wrapped__()  # type: ignore[attr-defined]
    book = QuestBook()
    book.add(LoaderQuestsFile.model_validate({"quests": [{"id": "q", "name": "Q", "objectives": [{"id": "t", "type": "talk", "mob": 1}]}]}))
    world.srv.quest_book = book
    hero = player(world, 1, name="Eroe")
    hero.set_class_level("warrior", 10)
    counted: list[str] = []
    monkeypatch.setattr(objectives, "add", lambda ch, counter, *a, **k: counted.append(counter))
    quest = book.quests["q"]
    for _ in range(2):
        assert state.start(hero, quest)
        state.advance(hero, quest, "t")
        assert state.complete(hero, quest)
    assert counted.count("zone_quests") == 1

    unequipped: list[object] = []
    monkeypatch.setattr(equipment, "unequip", lambda ch, pos: unequipped.append(pos))
    item = object()
    hero.equipped[ObjectWearPosition.WIELD] = item  # type: ignore[assignment]
    state._remove(hero, item)
    assert unequipped == [ObjectWearPosition.WIELD]


def test_die_player_poison_strength_deaths_marker_and_no_hole() -> None:
    """Caratterizzazione di `Creature.die` per un giocatore: la Forza tolta dal veleno torna, il veleno finisce,
    `deaths` segna la prima morte, la regola di un'estensione (`no_hole`) evita la perdita di esperienza."""
    from pachimud import hooks

    ch = Character(name="pg", strength=10, hit_points_current=30, hit_points_max=30, experience=1000)
    ch.poison_ticks, ch.poison_strength = 5, 3  # type: ignore[attr-defined]
    ch.srv = None  # type: ignore[assignment]
    ch.die()
    assert (ch.strength, ch.poison_strength, ch.poison_ticks) == (13, 0, 0)  # type: ignore[attr-defined]
    assert ch.trigger_vars["deaths"] == "1" and ch.hit_points_current == 15  # livello 1: metà dei massimali

    hooks.DEATH_RULES["test_no_hole"] = lambda victim, killer: True
    try:
        ch2 = Character(name="pg2", hit_points_current=30, hit_points_max=30, experience=1000)
        ch2.srv = None  # type: ignore[assignment]
        ch2.die()
        assert ch2.experience == 1000
    finally:
        hooks.DEATH_RULES.pop("test_no_hole", None)
