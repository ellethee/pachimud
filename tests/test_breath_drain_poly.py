"""Soffi dei mob, `energy drain` e `polymorph self`."""

from fakes import NS
from typing import Any

from pachimud.character.character import Character
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.fight import breath
from pachimud.fight.combat import armor_class, attacks_per_round, thac0
from pachimud.fight.immunity import pre_proc_dam
from pachimud.mob.mob import Mob
from pachimud.mob.schema.loader_mob import LoaderMob
from pachimud.skill.effects import run_effects
from pachimud.skill.handlers import CAST_WORD
from pachimud.skill.polymorph import AFFECT, form_name, form_proto, load_forms
from pachimud.skill.schema.loader_skill import LoaderSkill


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def setup(world: Any, room: Any, hp: int = 1000) -> tuple[Character, Character]:
    a = Character(srv=world, name="Alfa", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    b = Character(srv=world, name="Beta", class_levels={"mage": 30}, level=30, hit_points_current=hp, hit_points_max=hp)
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    names = ("fire_breath", "frost_breath", "energy_drain", "polymorph_self", "fear")
    world.skill_manager = NS(skills={n: spell(n) for n in names}, affect_skill=lambda n: None)
    world.nokill, world.cfg = False, NS(pvp=True, definition_roots=[PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    world.mob_manager = NS(mobs_protos={})
    return a, b


def test_il_soffio_fa_i_punti_ferita_di_chi_soffia_e_la_protezione_ne_toglie_tre_quarti(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = setup(world, room)
    monkeypatch.setattr(breath, "saves_spell", lambda *_: False)
    breath._BREATHS["fire"](a, b, 30)
    assert b.hit_points_current == 800  # 200 * 30 / 30
    monkeypatch.setattr(breath, "saves_spell", lambda *_: True)
    breath._BREATHS["frost"](a, b, 30)
    assert b.hit_points_current == 700  # il tiro salvezza dimezza
    monkeypatch.setattr(breath, "saves_spell", lambda *_: False)
    b.affects["PROT_BREATH_FIRE"] = 3
    breath._BREATHS["fire"](a, b, 30)
    assert b.hit_points_current == 650  # un quarto
    breath._BREATHS["frost"](a, b, 30)
    assert b.hit_points_current == 450  # la protezione dal fuoco non vale per il gelo
    b.affects["PROT_DRAGON_BREATH"] = 3
    breath._BREATHS["frost"](a, b, 30)
    assert b.hit_points_current == 400  # quella da ogni soffio si


def test_scelta_delle_vittime_e_mana_dei_soffi(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = setup(world, room)
    for _ in range(20):
        victims = breath.choose_victims(a, b)
        assert b in victims and a not in victims
    calls: list[Any] = []
    monkeypatch.setattr(breath, "breathe", lambda ch, target, cost, func: calls.append((cost, func)))
    a.mana_current = -50  # sotto zero ma in salute: niente
    breath.use_breath_weapon(a, b, 30, breath._BREATHS["fire"])
    assert calls == []
    a.hit_points_current = 50  # sotto la meta': soffia, ma dentro `-cost` non basta
    breath.use_breath_weapon(a, b, 30, breath._BREATHS["fire"])
    assert calls == []
    a.mana_current = -20
    breath.use_breath_weapon(a, b, 30, breath._BREATHS["fire"])
    assert calls[-1][0] == 30
    a.mana_current = -100  # oltre `-3*cost`: tossisce
    breath.use_breath_weapon(a, b, 30, breath._BREATHS["fire"])
    assert calls[-1] == (0, None)


def test_energy_drain_su_un_mob_toglie_un_livello_di_punti_ferita_e_di_esperienza(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import drain

    world, room, _ = fake_world
    a, _b = setup(world, room)
    mob = Mob(srv=world, name="ghoul", keywords="ghoul", is_mob=True, level=10, hit_points_current=100, hit_points_max=100, experience=1000)
    mob.room = room
    monkeypatch.setattr(drain, "saves_spell", lambda *_: False)
    run_effects(spell("energy_drain"), a, mob, 30)
    assert mob.hit_points_max == 90 and mob.experience == 900 and a.experience == 100
    assert a.alignment == -200  # 200 in meno di allineamento
    assert pre_proc_dam(mob, "drain", 10) == 10
    run_effects(spell("prot_energy_drain"), a, mob, 30)
    assert pre_proc_dam(mob, "drain", 10) == 5  # `immune`: la meta'


def test_polymorph_self_cambia_i_numeri_di_combattimento_e_si_toglie_con_return(fake_world: Any, make_object: Any) -> None:
    world, room, _ = fake_world
    a, _b = setup(world, room)
    wolf = LoaderMob(vnum=3094, keywords="wolf", short_description="un lupo", long_description="l", detailed_description="d", level=8,
                     thac0=14, attacks=2, armor_class=3, hp_dice="2d8+20", damage_dice="1d6+2")
    world.mob_manager.mobs_protos[3094] = wolf
    assert any(f["name"] == "wolf" and f["vnum"] == 3094 for f in load_forms([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS]))
    before = (a.hit_points_max, armor_class(a), thac0(a), attacks_per_round(a))

    from pachimud.object.enums import ObjectWearPosition as P

    helm = make_object(keywords="elmo", short_description="un elmo")
    a.equipped[P.HEAD] = helm
    token = CAST_WORD.set("wolf")
    try:
        from pachimud.skill.polymorph import polymorph_self

        polymorph_self(spell("polymorph_self"), a, a, 30)
    finally:
        CAST_WORD.reset(token)
    assert not a.equipped and helm in a.inventory  # l'elmo e' finito nello zaino
    assert a.is_affected(AFFECT) and form_proto(a) is wolf and form_name(a) == "Alfa un lupo"
    assert a.hit_points_max != before[0] and armor_class(a) == 30 and thac0(a) == 14 and attacks_per_round(a) == 2
    from pachimud.skill.effects import revert_affect

    a.hit_points_current = a.hit_points_max // 2  # a meta' vita nella forma: a meta' vita al ritorno
    revert_affect(a, AFFECT)
    assert abs(a.hit_points_current - before[0] // 2) <= 5  # la vita del lupo e' tirata a caso: la proporzione e' approssimata
    a.hit_points_current = before[0]
    assert (a.hit_points_max, armor_class(a), thac0(a), attacks_per_round(a)) == before and form_proto(a) is None


def test_fuoco_e_gelo_distruggono_lo_zaino_fino_al_primo_oggetto_che_ferma_il_ciclo(fake_world: Any, monkeypatch: Any, make_object: Any) -> None:
    world, room, _ = fake_world
    a, b = setup(world, room)
    monkeypatch.setattr(breath, "saves_spell", lambda *_: False)
    pane, scroll, ring = (make_object(vnum=n, short_description=n_) for n, n_ in ((1, "il pane"), (2, "il rotolo"), (3, "l'anello")))
    scroll.proto.object_type = "SCROLL"
    b.inventory[:] = [pane, scroll, ring]
    breath._BREATHS["fire"](a, b, 30)
    assert b.inventory == [scroll, ring]  # il pane brucia, il rotolo ferma il ciclo
    b.inventory[:] = [pane, ring]
    monkeypatch.setattr(breath, "saves_spell", lambda *_: True)
    breath._BREATHS["frost"](a, b, 30)
    assert b.inventory == [pane, ring]  # il tiro salvezza li salva tutti
    monkeypatch.setattr(breath, "saves_spell", lambda *_: False)
    breath._BREATHS["frost"](a, b, 30)
    assert b.inventory == []


def test_se_la_paura_fa_fuggire_tutti_il_drago_soffia_a_vuoto_e_non_fugge(fake_world: Any, monkeypatch: Any) -> None:
    """Soffio: la lista dei colpiti c'e' sempre (chi soffia e' nella stanza), quindi se qualcuno c'era il drago
    soffia e paga il mana anche quando la paura li ha fatti scappare tutti; tossisce e fugge solo senza nessuno o senza soffio."""
    world, room, _ = fake_world
    a, b = setup(world, room)
    monkeypatch.setattr(breath, "_fear", lambda ch, victim: room.characters_present.remove(victim))  # scappa
    fled: list[Any] = []
    monkeypatch.setattr(breath, "flee", lambda ch: fled.append(ch))
    a.mana_current = 100
    breath.breathe(a, b, 30, breath._BREATHS["fire"])
    assert fled == [] and a.mana_current == 70 and b.hit_points_current == 1000
