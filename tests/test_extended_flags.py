"""Flag estesi implementati: stanza (`NO_DROPPING`, `NO_WHERE`, `NO_THROW`, `NO_FLY`, `SERVICE`), mob (`NO_OPINIONS`) e oggetto
(`NO_FLOOR`, `NO_CONTAINERS`, `STAY_IN_ZONE`, `META_INVISIBLE`)."""

from types import SimpleNamespace as NS

from trap_helpers import _take_setup

from pachimud.character.entry_rules import apply_entry_rules
from pachimud.content.flags import catalog
from pachimud.zone.room.flag_helpers import room_has_flag
from pachimud.content.flags import IMPLIES
from pachimud.zone.room.room import Room


def test_gli_alias_italiani_valgono_come_il_nome_canonico() -> None:
    assert room_has_flag(NS(flags=["novolo"]), "NO_FLY") and room_has_flag(NS(flags=["NOPORTALI"]), "NO_SUMMON")
    assert all(f.implemented for f in (catalog("room")["NO_FLY"], catalog("mob")["NO_OPINIONS"], catalog("object_extra")["NO_FLOOR"]))
    assert catalog("room")["ARENA"].implemented


def test_non_si_posa_dove_c_e_noposo_e_un_oggetto_no_poso(make_object) -> None:
    from pachimud.command.actions_objects import drop_cmd

    c, room, bag, _, said = _take_setup(make_object, carried=True)
    room.flags = ["NOPOSO"]
    drop_cmd(c, "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.no_floor" and c.inventory == [bag]
    room.flags = []
    bag.state["extra_flags"] = ["NO_FLOOR"]
    drop_cmd(c, "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.drop.player.no_floor" and c.inventory == [bag]


def test_un_oggetto_no_contenitori_non_entra_in_un_contenitore(make_object) -> None:
    from pachimud.command.actions_objects import put_cmd

    c, room, bag, sword, said = _take_setup(make_object, carried=True)
    bag.proto.max_weight = 100  # type: ignore[attr-defined]
    apple = make_object(vnum=9, keywords="mela", short_description="una mela", weight=1, extra_flags=["NO_CONTAINERS"])
    c.inventory.append(apple)
    put_cmd(c, "mela", "sacco")  # type: ignore[call-arg]
    assert said[-1] == "commands.actions.put.player.no_container" and apple in c.inventory


def test_novolo_toglie_il_volo_e_non_lo_si_riottiene(make_object) -> None:
    from pachimud.skill.effects import apply_affect

    c, room, *_ = _take_setup(make_object)
    c.affects["FLYING"] = 5
    room.flags = ["NO_FLY"]
    apply_entry_rules(c, None, room)  # type: ignore[arg-type]
    assert "FLYING" not in c.affects
    apply_affect(c, "FLYING", 5, {})
    assert "FLYING" not in c.affects


def test_resta_in_zona_fa_sparire_l_oggetto_che_esce_dalla_sua_zona(make_object) -> None:
    from pachimud.character.character import Character

    zone_a, zone_b = NS(bottom_vnum=1, top_vnum=9), NS(bottom_vnum=10, top_vnum=19)
    old, new = NS(is_void=False, zone=zone_a, flags=[]), NS(is_void=False, zone=zone_b, flags=[])
    c = Character(name="Bo")
    c.srv = NS(zone_manager=NS(zones={1: zone_a, 2: zone_b}))  # type: ignore[assignment]
    c.player = NS(t=lambda key, **kw: key, send_message=lambda m: None)  # type: ignore[assignment]
    keep, gone = make_object(vnum=12), make_object(vnum=3, extra_flags=["RESTA_IN_ZONA"])
    c.inventory[:] = [keep, gone]
    apply_entry_rules(c, old, new)  # type: ignore[arg-type]
    assert gone not in c.inventory and keep in c.inventory
    stay = make_object(vnum=15, extra_flags=["STAY_IN_ZONE"])  # di zona_b: dentro la sua zona resta
    c.inventory.append(stay)
    apply_entry_rules(c, old, new)  # type: ignore[arg-type]
    assert stay in c.inventory


def test_meta_invisibile_lo_vedono_solo_gli_immortali(make_object) -> None:
    from pachimud.character.character import Character
    from pachimud.character.light import can_see_obj

    obj = make_object(extra_flags=["META_INVISIBLE"])
    mortal, god = Character(name="A", level=5), Character(name="B", level=60)
    assert not can_see_obj(mortal, obj) and can_see_obj(god, obj)


def test_servizio_implica_gli_altri_flag() -> None:
    from pachimud.zone.room.schema.loader_room import RoomProto

    room = Room.load_from_proto(RoomProto(vnum=1, name="s", description="d", flags=["SERVIZIO"]))
    assert len(IMPLIES["SERVICE"]) == 9 and all(room_has_flag(room, f) for f in IMPLIES["SERVICE"])


def test_i_flag_di_stanza_e_di_mob_si_normalizzano_alla_creazione() -> None:
    """`no-summon`, `mage` e gli alias valgono come il nome canonico anche nei test scritti a mano (`"NO_SUMMON" in room.flags`)."""
    from pachimud.mob.mob import Mob
    from pachimud.mob.schema.loader_mob import LoaderMob
    from pachimud.zone.room.schema.loader_room import RoomProto

    room = Room.load_from_proto(RoomProto(vnum=1, name="s", description="d", flags=["no-summon", "SERVIZIO"]))
    assert "NO_SUMMON" in room.flags and "SERVICE" in room.flags
    mob = Mob.from_proto(LoaderMob(
        vnum=2, keywords="x", short_description="x", long_description="x", detailed_description="x", level=1, thac0=18, armor_class=5,
        hp_dice="1d4+1", damage_dice="1d4+0", sex="MALE", area="porto", flags=["mage", "stay-zone"]))
    assert {"MAGIC_USER", "STAY_ZONE"} <= set(mob.flags)
