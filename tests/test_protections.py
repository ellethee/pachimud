"""Resistenze (`PreProcDam`), protezioni in `damage` (shield, globi, anti-magic shell, fireshield), protection from evil, dispel."""

from fakes import NS
from typing import Any, cast

from pachimud.character.character import Character
from pachimud.character.race.enums import ResistanceFlags
from pachimud.config.loader import load_yaml
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.fight import combat
from pachimud.fight.combat import armor_class, damage, thac0
from pachimud.fight.immunity import attack_element, pre_proc_dam
from pachimud.skill import effects
from pachimud.skill.effects import apply_affect, run_effects
from pachimud.skill.schema.loader_skill import LoaderSkill


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def two(world: Any, room: Any, *names: str) -> tuple[Character, Character]:
    a = Character(srv=world, name="Alfa", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    b = Character(srv=world, name="Beta", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    world.skill_manager = NS(skills={n: spell(n) for n in names}, affect_skill=lambda n: None)
    world.nokill = False
    world.cfg = NS(pvp=True)
    return a, b


def test_pre_proc_dam_razza_ed_effetti(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    assert pre_proc_dam(b, "fire", 10) == 10 and pre_proc_dam(b, None, 10) == 10 and pre_proc_dam(b, "boh", 10) == 10
    b.affect_mods["X"] = {"susc": int(ResistanceFlags.FIRE)}
    assert pre_proc_dam(b, "fire", 10) == 20
    b.affect_mods["Y"] = {"immune": int(ResistanceFlags.FIRE)}
    assert pre_proc_dam(b, "fire", 10) == 10  # doppio e poi meta'
    b.affect_mods["Z"] = {"m_immune": int(ResistanceFlags.FIRE)}
    assert pre_proc_dam(b, "fire", 10) == -1 and pre_proc_dam(b, "cold", 10) == 10
    assert attack_element("stab") == "pierce" and attack_element("claw") == "slash" and attack_element("hit") == "blunt"


def test_stone_skin_ca_e_dimezza_il_perforante(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "fireball")
    ca = armor_class(a)
    run_effects(spell("stone_skin"), a, a, 30)
    assert armor_class(a) == ca - 40 and a.affects["STONE_SKIN"] == 30
    assert pre_proc_dam(a, "pierce", 10) == 5 and pre_proc_dam(a, "slash", 10) == 10
    effects.revert_affect(a, "STONE_SKIN")
    assert armor_class(a) == ca and pre_proc_dam(a, "pierce", 10) == 10


def test_resistenza_elementale_dimezza_la_magia(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "fireball")
    fireball = spell("fireball")
    damage(a, b, 40, fireball)
    assert b.hit_points_current == 160
    run_effects(spell("prot_fire"), a, b, 30)
    assert b.affects["PROT_FIRE"] == 3
    damage(a, b, 40, fireball)
    assert b.hit_points_current == 140  # 20 invece di 40


def test_shield_ferma_il_magic_missile_e_anti_magic_ogni_magia(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "magic_missile", "fireball")
    apply_affect(b, "SHIELD", 5, {})
    damage(a, b, 30, spell("magic_missile"))
    assert b.hit_points_current == 200
    damage(a, b, 30, spell("fireball"))
    assert b.hit_points_current == 170
    apply_affect(b, "ANTI_MAGIC_SHELL", 1, {})
    damage(a, b, 30, spell("fireball"))
    assert b.hit_points_current == 170
    damage(a, b, 30)  # un colpo fisico passa
    assert b.hit_points_current == 140


def test_globi_fermano_le_magie_di_mago_per_livello(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "magic_missile", "fireball", "burning_hands")
    apply_affect(b, "GLOBE_MINOR_INV", 5, {})
    damage(a, b, 30, spell("magic_missile"))  # mago 1
    assert b.hit_points_current == 200
    damage(a, b, 30, spell("burning_hands"))  # mago 6: il globo minore non basta
    assert b.hit_points_current == 170
    apply_affect(b, "GLOBE_MAJOR_INV", 5, {})
    damage(a, b, 30, spell("burning_hands"))
    assert b.hit_points_current == 170
    damage(a, b, 30, spell("fireball"))  # mago 15: nessuno dei due
    assert b.hit_points_current == 140


def test_fireshield_rende_il_colpo_fisico(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "fireball")
    apply_affect(b, "FIRESHIELD", 3, {})
    damage(a, b, 30)
    assert b.hit_points_current == 170 and a.hit_points_current < 200
    hurt = a.hit_points_current
    apply_affect(a, "FIRESHIELD", 3, {})
    damage(a, b, 30)  # anche lui ha il fireshield: niente riflesso
    assert a.hit_points_current == hurt
    damage(a, b, 30, spell("fireball"))  # una magia non si riflette
    assert a.hit_points_current == hurt


def test_protection_from_evil_da_4_al_thac0_dei_malvagi(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    a.alignment = -500
    base = thac0(a, b)
    run_effects(spell("protection_from_evil"), b, b, 30)
    assert b.affects["PROTECT_EVIL"] == 24 and thac0(a, b) == base + 4
    a.alignment = 0
    assert thac0(a, b) == base  # solo contro i malvagi
    assert thac0(a) == base


def test_dispel_magic_toglie_gli_effetti_magici(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room, "shield", "haste", "stone_skin")
    apply_affect(b, "SHIELD", 5, {"ac": -10})
    apply_affect(b, "STONE_SKIN", 5, {})
    apply_affect(b, "BLIND", 5, {})
    said: list[str] = []
    b.message = said.append  # type: ignore[method-assign]
    run_effects(spell("dispel_magic"), a, b, 30)
    assert "SHIELD" not in b.affects and "STONE_SKIN" in b.affects and "BLIND" in b.affects and said == ["skill:shield.dispelled"]
    # anti-magic shell: chi lo erge si toglie i suoi effetti
    apply_affect(a, "HASTE", 5, {})
    run_effects(spell("anti_magic_shell"), a, a, 30)
    assert "HASTE" not in a.affects and a.affects["ANTI_MAGIC_SHELL"] == 1
    run_effects(spell("anti_magic_shell"), a, a, 30)  # gia' attivo: nulla


def test_dispel_magic_toglie_una_protezione_definita_solo_in_yaml(fake_world: Any) -> None:
    """Basta `dispellable: true`; senza il campo l'effetto resta. Senza testo `dispelled` si usa `wear_off`."""
    world, room, _ = fake_world
    a, b = two(world, room)
    base = {"name": "x", "effects": [{"type": "affect", "name": "RUNE_WARD"}], "messages": {"wear_off": "La runa si spegne."}}
    world.skill_manager.skills["rune_ward"] = LoaderSkill.model_validate({**base, "skill_id": "rune_ward"})
    said: list[str] = []
    b.message = said.append  # type: ignore[method-assign]
    apply_affect(b, "RUNE_WARD", 5, {})
    run_effects(spell("dispel_magic"), a, b, 30)
    assert "RUNE_WARD" in b.affects and said == []
    world.skill_manager.skills["rune_ward"] = LoaderSkill.model_validate({**base, "skill_id": "rune_ward", "dispellable": True})
    run_effects(spell("dispel_magic"), a, b, 30)
    assert "RUNE_WARD" not in b.affects and said == ["skill:rune_ward.wear_off"]


def test_globe_e_group_protection(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell("globe_minor_inv"), a, b, 30)
    assert b.affects["GLOBE_MINOR_INV"] == 3
    a.grouped = b.grouped = True
    b.following = a
    a.followers = [b]
    run_effects(spell("protection_from_evil_group"), a, a, 30)
    assert a.is_affected("PROTECT_EVIL") and b.is_affected("PROTECT_EVIL")
    assert combat is not None


def test_dispel_magic_messaggi_incondizionati_e_oggetti(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill.object_spells import dispel_magic_object

    world, room, _ = fake_world
    a, b = two(world, room, "shield", "haste")
    b.class_levels = {"warrior": 50}  # piu' forte di chi lancia: servono i tiri salvezza
    monkeypatch.setattr("pachimud.skill.builtin_handlers.saves_spell", lambda who, kind: True)  # li superano tutti
    apply_affect(b, "SHIELD", 5, {})
    apply_affect(b, "HASTE", 5, {})  # haste, slow, silence e barkskin non hanno tiro salvezza
    said: list[str] = []
    b.message = said.append  # type: ignore[method-assign]
    run_effects(spell("dispel_magic"), a, b, 30)
    assert "SHIELD" in b.affects and "HASTE" not in b.affects and said == ["skill:haste.dispelled"]
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import GenericProto

    obj = Object(GenericProto(vnum=1, keywords="x", short_description="x", long_description="x", object_type="TRASH",
                              extra_flags=["MAGIC", "BLESS", "GLOW"], affects={"HITROLL": 1}))
    sk = cast(Any, spell("dispel_magic"))
    dispel_magic_object(sk, a, obj, 30)
    assert "BLESS" not in obj.extra_flags and "MAGIC" in obj.extra_flags and obj.affects == {"HITROLL": 1}
    dispel_magic_object(sk, a, obj, 45)
    assert "MAGIC" not in obj.extra_flags and obj.affects == {} and "GLOW" in obj.extra_flags
    dispel_magic_object(sk, a, obj, 51)  # niente MAGIC ne' BLESS ormai: non ha nulla di magico
    assert "GLOW" in obj.extra_flags
