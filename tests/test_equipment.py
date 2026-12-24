"""Indossare, impugnare, togliere, mangiare e bere."""

from fakes import NS, races
from typing import Any, cast

import pytest

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.character.equipment import choose_flag
from pachimud.character.liquids import load_liquids
from pachimud.command.equipment import condition, drink_cmd, eat_cmd, remove_cmd, sip_cmd, taste_cmd, wear_cmd, wield_cmd
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.object.enums import ObjectWearPosition as P
from pachimud.object.object import Object
from pachimud.object.schema.loader_object import ArmorProto, DrinkConProto, FoodProto, GenericProto, WeaponProto

from test_mob_alive import mob as make_mob, world  # noqa: F401 - fixture: tre stanze in fila


def base(**kw: Any) -> dict[str, Any]:
    return dict(keywords=kw.pop("keywords", "x"), short_description=kw.pop("short", "un oggetto"), long_description="l", **kw)


def armor(*flags: str, **kw: Any) -> Object:
    return Object(ArmorProto(vnum=kw.pop("vnum", 1), object_type="ARMOR", wear_flags=["TAKE", *flags], armor_class=kw.pop("ac", 3), **base(**kw)))


def sword(weight: int = 5, flags=("TAKE", "WIELD"), **kw: Any) -> Object:
    return Object(WeaponProto(vnum=2, object_type="WEAPON", wear_flags=list(flags), weight=weight, **base(**kw)))


def pg(world: Any, room: Any, **kw: Any) -> tuple[Character, list[str]]:
    said: list[str] = []
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS])
    world.liquids = load_liquids([PACKAGED_DEFINITIONS])
    c = Character(srv=world, name="Bo", strength=kw.pop("strength", 12), hit_points_current=10, hit_points_max=10,
                  player=cast(Any, type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": said.append})()), **kw)
    c.room = room
    return c, said


def test_la_catena_dei_flag_sceglie_l_ultimo() -> None:
    assert choose_flag(armor("HEAD"), True) == "HEAD"
    assert choose_flag(sword(), False) is None and choose_flag(sword(), True) == "WIELD"
    assert choose_flag(armor("BODY", "HEAD"), False) == "BODY"  # BODY viene dopo HEAD nella catena


def test_indossare_e_togliere_cambia_la_ca(fake_world: Any) -> None:
    from pachimud.fight.combat import armor_class

    world, room, _ = fake_world
    c, _ = pg(world, room)
    helm = armor("HEAD", keywords="elmo")
    c.inventory.append(helm)
    before = armor_class(c)
    wear_cmd(c, "elmo")
    assert c.equipped[P.HEAD] is helm and helm not in c.inventory and armor_class(c) == before - 3 * 2
    remove_cmd(c, "elmo")
    assert not c.equipped and helm in c.inventory and armor_class(c) == before


def test_due_anelli_e_il_terzo_no(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _ = pg(world, room)
    rings = [Object(GenericProto(vnum=10 + i, object_type="TREASURE", wear_flags=["TAKE", "FINGER"], **base(keywords="anello"))) for i in range(3)]
    c.inventory.extend(rings)
    for _ in range(3):
        wear_cmd(c, "anello")
    assert {P.FINGER_L, P.FINGER_R} == set(c.equipped) and len(c.inventory) == 1


def test_impugnare_rispetta_il_peso_e_le_mani(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, strength=12)  # wield_w(12) = 12
    heavy, shield = sword(weight=40, keywords="mazza"), armor("SHIELD", keywords="scudo")
    c.inventory.extend([heavy, shield])
    wield_cmd(c, "mazza")
    assert P.WIELD not in c.equipped and "commands.actions.wear.errors.too_weak" in said  # 40 >= 3*12/2
    two_hands = sword(weight=15, keywords="spadone")
    c.inventory.append(two_hands)
    wear_cmd(c, "scudo")
    wield_cmd(c, "spadone")  # a due mani ma c'e' lo scudo
    assert P.SHIELD in c.equipped and P.WIELD not in c.equipped


def test_le_restrizioni_di_classe_e_l_allineamento(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, class_levels={"mage": 5}, level=5, alignment=1000)
    robe = armor("BODY", keywords="veste")
    robe.proto.extra_flags = ["ANTI_MAGE"]
    evil = armor("HEAD", keywords="elmo")
    evil.proto.extra_flags = ["ANTI_GOOD"]
    c.inventory.extend([robe, evil])
    wear_cmd(c, "veste")
    assert not c.equipped and "commands.actions.wear.errors.restricted" in said
    wear_cmd(c, "elmo")
    assert not c.equipped and evil in room.objects_present  # folgorato: cade a terra


def test_mangiare_e_bere(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, hunger=10, thirst=10, drunk=0)
    fish = Object(FoodProto(vnum=20, object_type="FOOD", hours=6, wear_flags=["TAKE"], **base(keywords="pesce")))
    c.inventory.append(fish)
    eat_cmd(c, "pesce")
    assert c.hunger == 16 and fish not in c.inventory
    mead = Object(DrinkConProto(vnum=21, object_type="DRINKCON", capacity=10, units=10, liquid="beer", wear_flags=["TAKE"], **base(keywords="boccale")))
    c.inventory.append(mead)
    drink_cmd(c, "boccale")
    assert mead.units < 10 and c.drunk > 0 and c.thirst > 10  # birra: ubriaca, disseta
    fountain = Object(GenericProto(vnum=22, object_type="FOUNTAIN", **base(keywords="fontana")))
    room.objects_present.append(fountain)
    thirst = c.thirst
    drink_cmd(c, "fontana")
    assert c.thirst >= thirst


def test_equip_bonus_sums_apply_affects_with_or_without_prefix() -> None:
    from fakes import NS as SimpleNamespace

    from pachimud.character.equipment import equip_bonus

    def item(aff: dict[str, int]):
        return SimpleNamespace(proto=SimpleNamespace(), affects=aff)

    ch = SimpleNamespace(equipped={1: item({"HITROLL": 2}), 2: item({"APPLY_HITROLL": 1, "ARMOR": -10})})
    assert equip_bonus(ch, "HITROLL") == 3 and equip_bonus(ch, "ARMOR", "AC") == -10


def test_sip_taste_e_peso_del_recipiente(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, _said = pg(world, room, hunger=10, thirst=10, drunk=0)
    mug = Object(DrinkConProto(vnum=21, object_type="DRINKCON", capacity=10, units=10, liquid="beer", wear_flags=["TAKE"], weight=12, **base(keywords="boccale")))
    c.inventory.append(mug)
    sip_cmd(c, "boccale")
    assert mug.units == 9 and mug.weight == 11
    taste_cmd(c, "boccale")  # su un recipiente vale come sip
    assert mug.units == 8
    fish = Object(FoodProto(vnum=20, object_type="FOOD", hours=2, wear_flags=["TAKE"], **base(keywords="pesce")))
    c.inventory.append(fish)
    taste_cmd(c, "pesce")
    assert c.hunger == 11 and fish in c.inventory
    taste_cmd(c, "pesce")
    assert fish not in c.inventory


def test_pour_fill_e_bevanda_permanente(fake_world: Any) -> None:
    from pachimud.command.equipment import fill_cmd, pour_cmd

    world, room, _ = fake_world
    c, _said = pg(world, room, hunger=10, thirst=10, drunk=0)
    a = Object(DrinkConProto(vnum=21, object_type="DRINKCON", capacity=10, units=6, liquid="beer", poisoned=True, weight=10, wear_flags=["TAKE"], **base(keywords="boccale")))
    b = Object(DrinkConProto(vnum=23, object_type="DRINKCON", capacity=4, units=0, wear_flags=["TAKE"], weight=3, **base(keywords="fiala")))
    c.inventory.extend([a, b])
    pour_cmd(c, "boccale", "fiala")
    assert (a.units, b.units, b.liquid, b.is_poisoned, b.weight) == (2, 4, "beer", True, 7)
    pour_cmd(c, "fiala", "out")
    assert b.units == 0 and b.liquid == "water" and not b.is_poisoned and b.weight == 3
    room.objects_present.append(Object(GenericProto(vnum=22, object_type="FOUNTAIN", **base(keywords="fontana"))))
    fill_cmd(c, "fiala")
    assert b.units == 4 and b.liquid == "water"
    perm = Object(DrinkConProto(vnum=24, object_type="DRINKCON", capacity=10, units=5, liquid="water", permanent=True, wear_flags=["TAKE"], **base(keywords="otre")))
    c.inventory.append(perm)
    sip_cmd(c, "otre")
    assert perm.units == 5


def test_luce_e_buio(fake_world: Any) -> None:
    from pachimud.character.light import burn, is_dark, is_lit
    from pachimud.object.schema.loader_object import LightProto

    world, room, _ = fake_world
    c, _said = pg(world, room)
    room.flags = ["DARK"]
    assert is_dark(room)
    torch = Object(LightProto(vnum=30, object_type="LIGHT", hours=2, wear_flags=["TAKE", "HOLD"], **base(keywords="torcia")))
    c.inventory.append(torch)
    from pachimud.command.equipment import hold_cmd

    hold_cmd(c, "torcia")
    assert is_lit(torch) and not is_dark(room)
    assert not burn(c) and burn(c)  # 2 ore: al secondo tick si spegne
    assert not is_lit(torch) and is_dark(room)
    room.flags = ["DARK", "BRIGHT"]
    assert not is_dark(room)


def test_apply_stat_restrizione_barbari_e_str_dei_mob(fake_world: Any, stock_classes: dict) -> None:
    from pachimud.character import equipment as eq
    from pachimud.command.actions_objects import take_cmd  # noqa: F401

    world, room, _ = fake_world
    c, _said = pg(world, room, strength=12)
    c.affect_mods = {}
    ring = armor("FINGER", keywords="anello")
    ring.proto.affects = {"STR": 2, "APPLY_HIT": 10}
    c.inventory.append(ring)
    wear_cmd(c, "anello")
    assert (c.strength, c.hit_points_max) == (14, 20) and c.affect_mods == {"eq:FINGER_L": {"strength": 2, "hit_points_max": 10}}
    c.hit_points_current = 20
    remove_cmd(c, "anello")
    assert (c.strength, c.hit_points_max, c.hit_points_current, c.affect_mods) == (12, 10, 10, {})
    c.class_levels, c.class_defs = {"barbarian": 5}, {"barbarian": stock_classes["barbarian"]}
    glow = armor("HEAD", keywords="elmo")
    glow.proto.extra_flags = ["GLOW"]
    c.inventory.append(glow)
    wear_cmd(c, "elmo")
    assert not c.equipped and glow in room.objects_present  # gettato via schifato
    c.strength = 8  # un mob con un'arma pesante guadagna la Forza che serve
    heavy = armor("WIELD", keywords="ascia")
    heavy.proto.weight = 60
    eq.give_min_str_to_wield(c, heavy)
    assert c.strength > 8


def test_apply_eta_peso_sesso_abilita_immunita_e_tetto_di_razza(fake_world: Any) -> None:
    from pachimud.character import equipment as eq
    from pachimud.character.enums import Sex
    from pachimud.character.race.enums import ResistanceFlags

    world, room, _ = fake_world
    c, _said = pg(world, room, strength=12, sex=Sex.MALE, height=170, weight=70)
    c.affect_mods = {}
    c.skill_percentages = {"kick": 40}
    ring = armor("FINGER", keywords="anello")
    ring.proto.affects = {"AGE": 5, "CHAR_WEIGHT": 10, "SEX": 1, "KICK": 10, "BACKSTAB": 7, "IMMUNE": 1 | 64, "APPLY_SUSC": 2}
    eq.apply_item(c, P.FINGER_L, ring)
    assert (c.weight, c.sex, c.skill_percentages) == (80, Sex.FEMALE, {"kick": 50, "backstab": 7})
    assert eq.age_bonus(c) == 5
    assert eq.mods_mask(c, "immune") == ResistanceFlags.FIRE | ResistanceFlags.SLASH and eq.mods_mask(c, "susc") == ResistanceFlags.COLD
    saved = {k: dict(v) for k, v in c.affect_mods.items()}  # come dopo un riavvio: il ricordo basta a togliere tutto
    c.affect_mods = saved
    eq.unapply_item(c, P.FINGER_L)
    assert (c.weight, c.sex, c.skill_percentages, c.affect_mods) == (70, Sex.MALE, {"kick": 40}, {})
    c.race_id = "x"
    c.__dict__.pop("race", None)
    world.race_manager = type("M", (), {"races": {"x": type("R", (), {"max_stats": type("S", (), {"strength": 13})(), "affected_by": 0})()}})()
    boost = armor("NECK", keywords="collana")
    boost.proto.affects = {"STR": 5}
    eq.apply_item(c, P.NECK_1, boost)
    assert c.strength == 13  # tetto di razza
    eq.unapply_item(c, P.NECK_1)
    assert c.strength == 12


def test_give_passa_l_oggetto_e_il_barbaro_rifiuta(fake_world: Any, stock_classes: dict) -> None:
    from pachimud.command.actions_objects import give_cmd

    world, room, _ = fake_world
    a, _s1 = pg(world, room)
    b, s2 = pg(world, room)
    b.name = "Ba"
    room.characters_present.extend([a, b])
    cup = armor("HEAD", keywords="elmo")
    a.inventory.append(cup)
    give_cmd(a, "elmo", "Ba")
    assert cup in b.inventory and cup not in a.inventory
    b.inventory.remove(cup)
    a.inventory.append(cup)
    cup.proto.extra_flags = ["MAGIC"]
    b.class_levels, b.class_defs = {"barbarian": 3}, {"barbarian": stock_classes["barbarian"]}
    give_cmd(a, "elmo", "Ba")
    assert cup in a.inventory and any("barbarian" in m for m in s2)


def test_arma_con_magia_la_lancia_sulla_vittima(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.fight import combat
    from pachimud.skill import effects

    world, room, _ = fake_world
    a, _s = pg(world, room)
    v, _s2 = pg(world, room)
    v.name = "Vi"
    cast: list[tuple[str, int]] = []
    world.skill_manager = type("M", (), {"skills": {"magic_missile": "SPELL"}})()
    monkeypatch.setattr(effects, "run_effects", lambda skill, ch, victim, level: cast.append((skill, level)))
    blade = sword()
    blade.proto.affects = {"WEAPON_SPELL:magic_missile": 1}
    combat._weapon_spell(a, v, blade)
    assert cast == [("SPELL", 4)]  # livello almeno 4
    combat._weapon_spell(a, v, sword())
    assert len(cast) == 1


def test_give_monete_ego_e_m_immune(fake_world: Any) -> None:
    from pachimud.character import ego
    from pachimud.character import equipment as eq
    from pachimud.command.actions_objects import give_cmd

    world, room, _ = fake_world
    a, _s1 = pg(world, room)
    b, s2 = pg(world, room)
    b.name = "Ba"
    room.characters_present.extend([a, b])
    a.gold, b.gold = 50, 0
    give_cmd(a, "30", "coins", "Ba")
    assert (a.gold, b.gold) == (20, 30)
    give_cmd(a, "99", "coins", "Ba")  # non basta
    assert (a.gold, b.gold) == (20, 30)
    gem = armor("HEAD", keywords="gemma")
    gem.overrides["cost"] = 100000
    b.level, b.class_levels = 5, {"warrior": 5}
    assert ego.refuses_gift(b, gem)  # ego 200 contro livello 5
    a.inventory.append(gem)
    give_cmd(a, "gemma", "Ba")
    assert gem in a.inventory and any("ego_victim" in m for m in s2)
    b.class_levels = {"warrior": 59}
    assert not ego.refuses_gift(b, gem)
    cheap = armor("HEAD", keywords="elmo")
    assert ego.ego_clash(b, cheap) == 1  # sotto il costo minimo: nessun ego

    ring = armor("NECK", keywords="anello")
    ring.proto.affects = {"APPLY_M_IMMUNE": 256, "APPLY_TRACK": 10}
    eq.apply_item(b, P.NECK_1, ring)
    assert b.skill_percentages["hunt"] == 10 and eq.mods_mask(b, "m_immune")
    eq.unapply_item(b, P.NECK_1)
    assert not eq.mods_mask(b, "m_immune") and "hunt" not in b.skill_percentages


def test_al_buio_chi_non_vede_legge_qualcuno(fake_world: Any) -> None:
    from pachimud.zone.room.room import seen_as

    world, room, _ = fake_world
    a, _ = pg(world, room)
    b, said_b = pg(world, room)
    room.flags = ["DARK"]
    a.name, b.name = "Alfa", "Beta"
    assert seen_as(b, a) != "Alfa"  # `t("someone")`: "qualcuno"
    room.flags = []
    assert seen_as(b, a) == "Alfa"


def test_zona_che_non_si_carica_viene_loggata_e_non_resta_a_meta(tmp_path, caplog, monkeypatch) -> None:
    from pachimud.zone.manager import ZoneManager
    from pachimud.zone.zone import Zone
    from pachimud.zone.lazy_rooms import LazyRooms

    zm = ZoneManager.__new__(ZoneManager)
    zm.rooms = LazyRooms()
    zone = Zone(vnum=1, name="Rotta", bottom_vnum=1, top_vnum=9, path=str(tmp_path))
    zm.zones = {1: zone}
    def boom(self, z):
        raise ValueError("object_type non valido")

    monkeypatch.setattr(ZoneManager, "load_zone", boom)
    assert zm.load_zone_by_room(5) is None
    assert "Rotta" in caplog.text and "non caricata" in caplog.text
    assert zm.load_zone_by_room(50) is None and "nessuna zona" in caplog.text


def test_get_rifiutato_per_ego(fake_world: Any) -> None:
    from pachimud.command.actions_objects import take_cmd

    world, room, _ = fake_world
    c, said = pg(world, room)
    c.level, c.class_levels = 5, {"warrior": 5}
    gem = armor("HEAD", keywords="gemma")
    gem.overrides["cost"] = 100000
    room.objects_present.append(gem)
    cast(Any, take_cmd)(c, "gemma")
    assert gem in room.objects_present and any("take.player.ego" in m for m in said)


def test_messaggi_di_colpo_livello_verbo_e_punto(fake_world: Any) -> None:
    from pachimud.fight import messages

    assert [messages.level(d) for d in (0, 1, 2, 3, 4, 5, 10, 11, 15, 16, 25, 26, 35, 36, 45, 46)] == [0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8]
    sword = Object(WeaponProto(vnum=40, object_type="WEAPON", weapon_type=11, wear_flags=["TAKE", "WIELD"], **base(keywords="spada")))
    assert messages.attack_name(sword) == "pierce" and messages.attack_name(None) == "hit"
    cast(WeaponProto, sword.proto).weapon_type = 99
    assert messages.attack_name(sword) == "hit"
    assert messages.hit_location() in messages.LOCATIONS


def test_lingue_storpiano_e_si_capiscono_secondo_la_conoscenza(monkeypatch) -> None:
    from pachimud.character.character import Character
    from pachimud.character.speech import spoken, understands

    elf = Character(name="Elf", speaks="elvish", skill_percentages={"lang_elvish": 95})
    human = Character(name="Umano", speaks="common", skill_percentages={"lang_common": 95})
    monkeypatch.setattr("pachimud.character.speech.randint", lambda a, b: 1)
    assert spoken(elf, "ciao amico") == "ciao amico"  # 1 < 95: tutte le parole riescono
    elf.skill_percentages["lang_elvish"] = 0
    assert spoken(elf, "ciao amico") != "ciao amico"  # nessuna parola riesce: parole a caso
    elf.skill_percentages["lang_elvish"] = 95
    assert not understands(human, elf, "ciao amico")  # l'umano non sa l'elfico (0%)
    human.skill_percentages["lang_elvish"] = 95
    assert understands(human, elf, "ciao amico")


def test_ride_check_mount_ego_e_cadute(monkeypatch) -> None:
    from pachimud.character.character import Character
    from pachimud.character.enums import Position
    from pachimud.character.riding import dismount, fall_off, is_rideable, mount_ego_check, ride_check
    from pachimud.mob.mob import Mob

    rider: Any = Character(name="Cav", class_levels={"ranger": 10}, skill_percentages={"ride": 100})
    horse: Any = Mob(is_mob=True, name="cavallo", race_id="horse", level=10, srv=NS(race_manager=NS(races=races())))
    assert is_rideable(horse) and not is_rideable(rider)
    monkeypatch.setattr("pachimud.character.riding.randint", lambda a, b: 1)
    assert ride_check(rider, 0)  # 1 > 100 + 0 e' falso: riesce
    monkeypatch.setattr("pachimud.character.riding.randint", lambda a, b: 90)
    rider.skill_percentages["ride"] = 0
    assert not ride_check(rider, 0) and rider.skill_percentages["ride"] == 2  # sbaglia e impara (+2)
    # un cavallo di livello 10 contro un ranger di livello 10 con ride 100: ego basso, non si ribella
    rider.skill_percentages["ride"] = 100
    assert mount_ego_check(rider, horse) < 0
    horse.level = 40  # oltre il 15 conta il doppio
    assert mount_ego_check(rider, horse) > 5
    rider.mounted_on, horse.ridden_by = horse, rider
    dismount(rider, horse, Position.SITTING)
    assert rider.mounted_on is None and horse.ridden_by is None and rider.position == Position.SITTING
    rider.mounted_on, horse.ridden_by = horse, rider
    rider.message = lambda m: None
    fall_off(rider, horse)
    assert rider.mounted_on is None


def test_emote_dice_alla_stanza(fake_world: Any) -> None:
    from pachimud.command.socials import emote

    world, room, _ = fake_world
    c, said = pg(world, room)
    emote(c)  # senza testo: "Si... ma cosa?"
    emote(c, "ulula", "alla", "luna")
    assert said[0] == "commands.socials.emote.errors.what" and "commands.socials.emote.player.message" in said[1]


def test_heat_blind_e_immunita_hold(fake_world: Any, stock_classes: dict) -> None:
    from pachimud.fight.immunity import holds_immune
    from pachimud.skill.effects import heat_blind

    world, room, _ = fake_world
    c, said = pg(world, room)
    room.flags = ["DARK"]
    heat_blind(c)  # senza infravisione: niente
    assert "BLIND" not in c.affects
    c.affects["INFRARED"] = 10
    heat_blind(c)
    assert "BLIND" in c.affects and 1 <= c.affects["BLIND"] <= 4 and "magic.heat_blind" in said
    c.affects.pop("BLIND")
    room.flags = []  # stanza illuminata: niente
    heat_blind(c)
    assert "BLIND" not in c.affects
    monk = {"monk": stock_classes["monk"]}
    assert holds_immune(cast(Any, NS(levels={"monk": 11}, class_defs=monk)))
    assert not holds_immune(cast(Any, NS(levels={"monk": 10}, class_defs=monk)))


def test_livello_minimo_e_massimo_dell_oggetto(fake_world: Any) -> None:
    from pachimud.character.equipment import restriction

    world, room, _ = fake_world
    c, _said = pg(world, room, class_levels={"warrior": 5}, level=5)
    helm = armor("HEAD", min_level=10)
    cap = armor("HEAD", max_level=3)
    assert restriction(c, helm) == "level_low" and restriction(c, cap) == "level_high"
    assert restriction(c, armor("HEAD", min_level=5, max_level=5)) is None


def test_remove_non_toglie_il_maledetto_neanche_col_numero_o_con_all(fake_world: Any) -> None:
    """`ITEM_NODROP`: `remove <nome>` lo rifiutava gia'; ora anche `remove <numero>` e `remove all`, che tolgono il resto."""
    from pachimud.command.equipment import _worn

    world, room, _ = fake_world
    c, said = pg(world, room)
    helm, ring = armor("HEAD", keywords="elmo"), armor("FINGER", keywords="anello", extra_flags=["NODROP"])
    c.inventory += [helm, ring]
    wear_cmd(c, "elmo")
    wear_cmd(c, "anello")
    remove_cmd(c, str(1 + [o for _, o in _worn(c)].index(ring)))
    assert ring in c.equipped.values() and said[-1] == "commands.actions.remove.errors.cursed"
    said.clear()
    remove_cmd(c, "all")
    assert list(c.equipped.values()) == [ring] and helm in c.inventory and ring not in c.inventory
    assert said.count("commands.actions.remove.errors.cursed") == 1
    c.class_levels = {"mage": 51}  # un immortale si', come per `drop`
    remove_cmd(c, "all")
    assert not c.equipped and ring in c.inventory


def test_remove_all_non_fa_scattare_il_trigger_remove_ma_remove_nome_si(fake_world: Any, monkeypatch: Any) -> None:
    """L'evento `remove` dell'oggetto scatta per `remove <nome>` e `remove <numero>`, non per `remove all`."""
    from pachimud.character import equipment as eq_mod

    world, room, _ = fake_world
    c, said = pg(world, room)
    helm = armor("HEAD", keywords="elmo")
    c.inventory.append(helm)
    wear_cmd(c, "elmo")
    fired: list[str] = []
    monkeypatch.setattr(eq_mod.engine, "fire_block", lambda *a, **kw: a[1] == "remove" and not fired.append(a[1]))  # blocca solo `remove`, e lo registra
    remove_cmd(c, "all")
    assert not c.equipped and helm in c.inventory and fired == []
    wear_cmd(c, "elmo")
    remove_cmd(c, "elmo")
    assert helm in c.equipped.values() and fired == ["remove"]


def test_remove_accetta_una_lista_di_numeri(fake_world: Any) -> None:
    """`remove 1,3`: i numeri sono quelli di `equipment` prima di togliere qualcosa; uno inesistente da' il suo messaggio e si prosegue;
    una virgola seguita da una non-cifra (o dal nulla) chiude la lista."""
    from pachimud.command.equipment import _worn

    world, room, _ = fake_world
    c, said = pg(world, room)
    helm, ring, boots = armor("HEAD", keywords="elmo"), armor("FINGER", keywords="anello"), armor("FEET", keywords="stivali")
    c.inventory += [helm, ring, boots]
    for word in ("elmo", "anello", "stivali"):
        wear_cmd(c, word)
    order = [o for _, o in _worn(c)]
    remove_cmd(c, "1,3,9")
    assert [o for o in c.equipped.values()] == [order[1]] and order[0] in c.inventory and order[2] in c.inventory
    assert said[-1] == "commands.actions.remove.errors.no_number"
    said.clear()
    remove_cmd(c, "1,x")  # la lista si ferma alla `x`: il primo (ora l'anello) si toglie
    assert not c.equipped and "commands.actions.remove.errors.no_number" not in said



def test_un_mob_mangia_e_beve_senza_fame_ne_sete(world: Any) -> None:  # noqa: F811
    """Un seguace affascinato obbedisce a `order <mob> eat/drink`: un mob non ha fame, sete ne' sbornia (`condition` vale -1) e non c'e' nulla da controllare."""
    world.srv.liquids = load_liquids([PACKAGED_DEFINITIONS])
    m = make_mob(world, 1, name="Gatto")
    assert condition(m, "hunger") == condition(m, "thirst") == condition(m, "drunk") == -1
    fish = Object(FoodProto(vnum=20, object_type="FOOD", hours=6, wear_flags=["TAKE"], **base(keywords="pesce")))
    m.inventory.append(fish)
    eat_cmd(m, "pesce")
    assert fish not in m.inventory
    mead = Object(DrinkConProto(vnum=21, object_type="DRINKCON", capacity=10, units=10, liquid="beer", wear_flags=["TAKE"], **base(keywords="boccale")))
    m.inventory.append(mead)
    drink_cmd(m, "boccale")
    assert mead.units < 10
    sip_cmd(m, "boccale")


def _mug(units: int = 10, capacity: int = 10, **kw: Any) -> Object:
    return Object(DrinkConProto(vnum=21, object_type="DRINKCON", capacity=capacity, units=units, liquid="beer", wear_flags=["TAKE"], **kw, **base(keywords="boccale")))


def test_bere_un_liquido_che_non_esiste_non_fa_nulla(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, hunger=10, thirst=10, drunk=0)
    world.liquids = {}
    mug = _mug()
    c.inventory.append(mug)
    drink_cmd(c, "boccale")
    assert mug.units == 10 and (c.hunger, c.thirst, c.drunk) == (10, 10, 0) and said == []


def test_bere_avvisa_la_stanza_ma_non_chi_beve(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, hunger=10, thirst=10, drunk=0)
    _other, heard = pg(world, room)
    c.inventory.append(_mug())
    sip_cmd(c, "boccale")
    assert heard == ["commands.actions.sip.room.done"]
    assert "commands.actions.sip.player.done" in said and "commands.actions.sip.room.done" not in said


@pytest.mark.parametrize(
    ("conditions", "key"),
    [({"hunger": 10, "thirst": 0, "drunk": 15}, "drunk"), ({"hunger": 24, "thirst": 0, "drunk": 0}, "full")],
)
def test_bere_dice_se_si_e_ubriachi_o_sazi(fake_world: Any, conditions: dict[str, int], key: str) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room, **conditions)
    c.inventory.append(_mug())
    drink_cmd(c, "boccale")
    assert f"commands.actions.drink.player.{key}" in said


@pytest.mark.parametrize("sip", [True, False])
def test_bere_veleno_avvelena_secondo_la_quantita(fake_world: Any, monkeypatch: Any, sip: bool) -> None:
    from pachimud.command import equipment as module

    world, room, _ = fake_world
    c, said = pg(world, room, hunger=10, thirst=10, drunk=0)
    doses: list[int] = []
    monkeypatch.setattr(module, "apply_poison", lambda ch, amount: doses.append(amount))
    mug = _mug(poisoned=True)
    c.inventory.append(mug)
    (sip_cmd if sip else drink_cmd)(c, "boccale")
    assert doses == [3 if sip else (10 - mug.units) * 3]
    assert "commands.actions.drink.player.strange" in said


@pytest.mark.parametrize(("capacity", "kept"), [(10, False), (20, True)])
def test_un_recipiente_vuoto_si_butta_solo_se_piccolo(fake_world: Any, capacity: int, kept: bool) -> None:
    world, room, _ = fake_world
    c, _said = pg(world, room, hunger=10, thirst=10, drunk=0)
    mug = _mug(units=1, capacity=capacity)
    c.inventory.append(mug)
    sip_cmd(c, "boccale")
    assert mug.units == 0 and (mug in c.inventory) is kept


def test_move_to_room_verso_una_stanza_che_non_esiste_non_sposta(fake_world: Any) -> None:
    world, room, _ = fake_world
    c, said = pg(world, room)
    c.move_to_room(999)
    assert c.room is room and said == ["commands.movement.move.errors.no_exit"]
