"""Come si vedono creature e oggetti: marcatori, aure, effetti attivi."""

from types import SimpleNamespace
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.look import affect_lines, object_marks, position_key, room_lines
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import GenericProto
from pachimud.skill.schema.loader_skill import LoaderSkill


def pg(name: str, world: Any, room: Any, **kw: Any) -> Character:
    """Un personaggio il cui `t` restituisce la chiave e il parametro `player`/`target`."""
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: f"{k}|{a.get('player', a.get('target', ''))}", "send_message": lambda s, m: None})()
    c = Character(srv=world, name=name, hit_points_current=10, hit_points_max=10, player=cast(Any, pl), **kw)  # type: ignore[arg-type]
    c.room = room
    return c


def test_marcatori_della_stanza_e_aure(fake_world: Any) -> None:
    world, room, _ = fake_world
    seer = pg("Seer", world, room, affects={"DETECT_EVIL": 5})
    villain = pg("Vil", world, room, alignment=-500, affects={"INVISIBLE": 5, "CHARM": 5, "SANCTUARY": 5})
    lines = room_lines(seer, villain)
    assert "room.mark.evil" in lines[0] and "room.mark.invisible" in lines[0] and "room.mark.charm" in lines[0]
    assert lines[1].startswith("room.aura.sanctuary")
    blind = pg("Blind", world, room)  # senza DETECT_EVIL non c'e' alone rosso
    assert "room.mark.evil" not in room_lines(blind, villain)[0]
    dark = pg("Dark", world, room, affects={"SANCTUARY": 5, "GLOBE_DARKNESS": 5})
    assert [x.split("|")[0] for x in room_lines(seer, dark)[1:]] == ["room.aura.darkness"]  # il globo copre l'aura


def test_posizione_con_le_sue_varianti(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = pg("A", world, room), pg("B", world, room)
    assert position_key(a, b) == "standing"
    b.affects["FLYING"] = 5
    assert position_key(a, b) == "flying"
    b.position, b.fighting = Position.FIGHTING, a
    assert position_key(a, b) == "fighting_you" and position_key(b, a) == "standing"
    b.fighting = None
    assert position_key(a, b) == "fighting_air"
    room.sector_type = 7  # WATER_NOSWIM
    b.position = Position.SLEEPING
    assert position_key(a, b) == "sleeping_water"


def test_effetti_attivi_una_riga_per_magia(fake_world: Any) -> None:
    world, room, _ = fake_world
    skill = LoaderSkill(skill_id="fly", name="fly", effects=[{"type": "affect", "name": "FLYING"}], messages={"look": {"en": "{target} is flying"}})
    other = LoaderSkill(skill_id="fly_group", name="fg", effects=[{"type": "affect", "name": "FLYING"}], messages={"look": {"en": "x"}})
    world.skill_manager = SimpleNamespace(
        skills={s.skill_id: s for s in (skill, other)},
        affect_skill=lambda name: next((s for s in (skill, other) if any(e.get("name") == name for e in s.effects)), None),
    )
    viewer, target = pg("V", world, room), pg("T", world, room, affects={"FLYING": 4, "UNKNOWN": 1})
    assert affect_lines(viewer, target) == ["skill:fly.look|T"]


def test_marcatori_degli_oggetti(fake_world: Any) -> None:
    world, room, _ = fake_world
    obj = Object(GenericProto(vnum=1, object_type="TRASH", keywords="x", short_description="s", long_description="l",
                              extra_flags=["MAGIC", "GLOW", "ANTI_GOOD"]))
    assert object_marks(pg("A", world, room), obj).split("|")[0] == "room.mark.obj_glow"  # senza detect si vede solo il bagliore
    seer = pg("B", world, room, affects={"DETECT_MAGIC": 5, "DETECT_EVIL": 5})
    out = object_marks(seer, obj)
    assert "obj_evil" in out and "obj_magic" in out and "obj_glow" in out


def test_afk_nella_stanza(fake_world: Any) -> None:
    world, room, _ = fake_world
    seer, away = pg("S", world, room), pg("Away", world, room)
    assert "room.mark.afk" not in room_lines(seer, away)[0]
    away.afk = True
    assert "room.mark.afk" in room_lines(seer, away)[0]


def test_oggetti_al_plurale_e_condizione_dell_armatura(fake_world: Any) -> None:
    from pachimud.object.schema.loader_object import ArmorProto

    world, room, _ = fake_world
    seer = pg("A", world, room)
    kw: dict[str, Any] = dict(vnum=1, object_type="ARMOR", keywords="x", short_description="s", long_description="l", armor_class=10)
    gloves = Object(ArmorProto(wear_flags=["TAKE", "HANDS"], **kw))
    assert "obj_cond_excellent_pl" in object_marks(seer, gloves)
    assert "obj_cond_" not in object_marks(seer, gloves, condition=False)  # nella stanza (modo 0) niente condizioni
    helm = Object(ArmorProto(wear_flags=["TAKE", "HEAD"], **kw))
    helm.overrides["armor_class"] = 6  # soglie su 10: <2 distrutta, <3 da riparare, <5 buona, <10 ottima
    assert "obj_cond_very_good|" in object_marks(seer, helm)
    helm.overrides["armor_class"] = 4
    assert "obj_cond_good|" in object_marks(seer, helm)
    helm.overrides["armor_class"] = 2
    assert "obj_cond_repair|" in object_marks(seer, helm)
    helm.overrides["armor_class"] = 1
    assert "obj_cond_destroyed|" in object_marks(seer, helm)


def test_sense_life_una_riga_per_giocatore_e_per_gruppo_di_mob(fake_world: Any) -> None:
    from pachimud.mob.mob import Mob
    from pachimud.zone.room.room import Room

    world, room, _ = fake_world
    seer = pg("Seer", world, room, affects={"SENSE_LIFE": 5})
    hidden = [pg(n, world, room, hidden=True) for n in ("P1", "P2")]
    mobs = [Mob(srv=world, name="orco", keywords="orco", is_mob=True, vnum=7, hit_points_current=5, hit_points_max=5, hidden=True) for _ in range(3)]  # type: ignore[arg-type]
    room.characters_present.extend(mobs)  # i personaggi entrano da soli (`c.room = room`)
    out = Room._sensed(cast(Any, room), seer).splitlines()
    assert len(out) == 3 and sum("sense_life_many" in x for x in out) == 1  # due giocatori, un gruppo di tre mob
