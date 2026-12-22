"""`Creature` e' la base comune di `Character` e `Mob`, che non si ereditano piu' a vicenda."""

from fakes import stock_class_files
from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position, Sex
from pachimud.mob.mob import Mob
from pachimud.mob.schema.loader_mob import LoaderMob


def test_hierarchy() -> None:
    assert issubclass(Character, Creature) and issubclass(Mob, Creature)
    assert not issubclass(Mob, Character) and not issubclass(Character, Mob)


def test_shared_methods() -> None:
    for creature in (Character(), Mob()):
        creature.position = Position.SLEEPING
        assert creature.is_sleeping and not creature.is_fighting


def test_mob_from_proto() -> None:
    proto = LoaderMob(
        vnum=7, keywords="topo", short_description="un topo", long_description="x", detailed_description="x",
        level=3, thac0=18, armor_class=5, hp_dice="2d4+10", damage_dice="1d6+2", gold=15, sex="MALE",
        alignment=-5, area="porto", flags=["SENTINEL"], strength=12,
    )
    mob = Mob.from_proto(proto)
    assert (mob.vnum, mob.level, mob.gold, mob.sex, mob.alignment, mob.area) == (7, 3, 15, Sex.MALE, -5, "porto")
    assert mob.is_mob and mob.strength == 12 and (mob.damage_dice_count, mob.damage_die_size, mob.damage_bonus) == (1, 6, 2)
    assert 12 <= mob.hit_points_max <= 18 and mob.hit_points_current == mob.hit_points_max
    mob.flags.append("AGGRESSIVE")
    assert proto.flags == ["SENTINEL"]  # il prototipo condiviso non cambia


def test_mob_name_is_short_description() -> None:
    base: dict[str, Any] = dict(
        vnum=1, keywords="x", short_description="una guardia", long_description="x", detailed_description="x",
        level=1, thac0=18, armor_class=5, hp_dice="1d4+1", damage_dice="1d4+0", sex="MALE", area="porto",
    )
    assert Mob.from_proto(LoaderMob(**base)).name == "una guardia"
    assert Mob.from_proto(LoaderMob(**base, name="Guardia")).name == "Guardia"


def test_carry_limits(make_object) -> None:
    mob = Mob(level=10, strength=10, dexterity=12)
    assert mob.max_carry_weight == 115 * 10 + 10 * 25
    assert mob.max_carry_number == 24 + 2 * 12 + 10
    assert Mob(level=4).max_carry_weight == 100 and Mob(level=4).max_carry_number == 28  # stat a 0: solo livello
    mob.take(make_object(weight=1400))
    assert mob.can_carry(make_object(weight=0)) and not mob.can_carry(make_object(weight=1))
    assert (mob.carried_weight, mob.carried_number) == (1400, 1)


def test_void_room_stays_empty() -> None:
    """VOID_ROOM e' condivisa: assegnarla a una creatura non la deve popolare."""
    from pachimud.zone.room.room import VOID_ROOM

    creature = Creature.__new__(Creature)  # basta il setter, non serve un server
    creature.room = VOID_ROOM
    assert creature.current_room_vnum == VOID_ROOM.vnum
    assert VOID_ROOM.characters_present == []


def test_save_if_dirty_sees_in_place_changes(monkeypatch) -> None:
    import asyncio

    saved: list[int] = []

    async def fake_save(self) -> bool:
        saved.append(1)
        return True

    monkeypatch.setattr(Character, "save_to_db", fake_save)
    c = Character()
    assert asyncio.run(c.save_if_dirty()) and len(saved) == 1
    assert not asyncio.run(c.save_if_dirty())  # niente di nuovo: non salva
    c.known_skill_ids.append("bash")  # modifica in place, __setattr__ non la vede
    assert asyncio.run(c.save_if_dirty()) and len(saved) == 2
    assert not asyncio.run(c.save_if_dirty())


def test_exp_to_next_level_from_class_tables() -> None:
    from pachimud.character.classes.base_class import BaseClass

    for name in ("mage", "cleric", "warrior", "thief"):
        cls = BaseClass.load_from_yaml(stock_class_files()[name])
        assert len(cls.exp_per_level) == 61 and cls.exp_per_level[0] == 0
        assert cls.exp_to_next_level(1, 0) == cls.exp_per_level[2]
        assert cls.exp_to_next_level(60, 0) == 0
        # oltre la soglia manca un numero negativo (come in `score` di LeU): non si ferma a zero
        assert cls.exp_to_next_level(1, cls.exp_per_level[2] + 10) == -10


def test_die_player_respawns_and_mob_leaves_room(fake_world) -> None:
    world, start, elsewhere = fake_world
    from fakes import NS as SimpleNamespace

    player = SimpleNamespace(t=lambda key, **_: key, send_message=lambda _: None, show_room=lambda **_: None)
    pg = Character(srv=world, player=player, hit_points_current=3)
    pg.room = start
    assert pg.take_damage(5) and not pg.is_dead and pg.hit_points_current == 1
    assert pg.room is elsewhere  # rinasce in `start_room`, che nel mondo finto e' la stanza 2
    mob = Mob(srv=world, hit_points_current=2)
    mob.room = start
    assert not mob.take_damage(1) and mob.take_damage(1)
    assert mob.is_dead and mob not in start.characters_present and mob.room.is_void


def test_room_of_a_character_without_saved_room_is_void() -> None:
    """Un vecchio salvataggio ha la stanza NULL: `room` non va in errore (il login lo sposta nella stanza iniziale)."""
    from pachimud.zone.room.room import VOID_ROOM

    c = Character(name="Vecchio")
    c.current_room_vnum = None  # type: ignore[assignment]
    assert c.room is VOID_ROOM


def test_money_and_experience_stay_within_the_32_bit_columns(caplog: Any) -> None:
    """Le colonne sono `INTEGER` (32 bit): oltre 2.147.483.647 il salvataggio su PostgreSQL fallirebbe. Ogni scrittura (`+=` di kill,
    negozi, banca, quest, `mpgive*`, estensioni) passa da `Character.__setattr__`, che taglia e lo scrive nel log; sotto zero non si va."""
    from pachimud.character.character import MAX_COUNTER

    c = Character(name="Creso", gold=10)
    with caplog.at_level("WARNING"):
        c.gold += MAX_COUNTER
        c.bank_gold = MAX_COUNTER
        c.bank_gold += 1
        c.experience = 3 * MAX_COUNTER
        c.quest_points = -5
    assert (c.gold, c.bank_gold, c.experience, c.quest_points) == (MAX_COUNTER, MAX_COUNTER, MAX_COUNTER, 0)
    assert len([r for r in caplog.records if "Creso" in r.getMessage()]) == 4  # il `bank_gold = MAX_COUNTER` giusto non si segnala
    c.gold -= 100
    assert c.gold == MAX_COUNTER - 100 and Mob(gold=3 * MAX_COUNTER).gold == 3 * MAX_COUNTER  # i mob non si salvano: nessun tetto
