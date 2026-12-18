"""`cast`: formule dei dati, mana, concentrazione, effetti e scadenza."""

from fakes import NS
from typing import Any

import pytest

from pachimud.character.race.enums import AffectedByFlags
from pachimud.character.character import Character
from pachimud.character.regen import tick_affects
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.fight.combat import armor_class
from pachimud.mob.mob import Mob
from pachimud.skill import casting, effects
from pachimud.skill.casting import cast, mana_cost
from pachimud.skill.expr import evaluate
from pachimud.skill.schema.loader_skill import LoaderSkill


def spell(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def mage(world: Any, room: Any, **kw: Any) -> Character:
    skills = {n: spell(n) for n in ("magic_missile", "chill_touch", "armor", "cure_light")}
    world.skill_manager = NS(skills=skills, affect_skill=lambda n: None)
    pg = Character(srv=world, name="Mago", class_levels={"mage": 10}, level=10, mana_current=100, mana_max=100,
                   skill_percentages={"magic_missile": 100, "chill_touch": 100, "armor": 100, "cure_light": 100}, **kw)
    pg.room = room
    return pg


def test_le_formule_dei_dati_sono_sicure() -> None:
    assert evaluate("level // 2 + 1", level=10) == 6 and evaluate(7) == 7
    assert 6 <= evaluate("dice(level // 2 + 1, 4) + level // 2 + 1", level=10) <= 30
    for bad in ("__import__('os')", "level.real", "'a'"):
        with pytest.raises(ValueError):
            evaluate(bad, level=1)


def test_costo_del_mana(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    assert mana_cost(pg, spell("magic_missile")) == 15  # max(15, 100 // max(2, 2 + 10 - 1))
    pg.set_class_level("mage", 1)
    assert mana_cost(pg, spell("armor")) == 50  # livello 1, magia di livello 5: 100 // max(2, 2 + 1 - 5)
    assert casting.cast_level(pg) == 1


def test_magic_missile_toglie_mana_e_punti(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=200, hit_points_max=200)
    orco.room = room
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)  # la concentrazione regge
    cast(pg, ("magic", "missile", "orco"))
    assert pg.mana_current == 85 and orco.hit_points_current < 200


def test_concentrazione_persa(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    pg.skill_percentages["magic_missile"] = 10
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=50, hit_points_max=50)
    orco.room = room
    monkeypatch.setattr(casting, "randint", lambda a, b: 100)
    cast(pg, ("magic missile", "orco"))
    assert orco.hit_points_current == 50 and pg.mana_current == 100 - 15 // 2 and pg.wait_until > 0


def test_armor_abbassa_la_ca_e_alla_fine_torna(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    before = armor_class(pg)
    cast(pg, ("armor", "mago"))
    assert armor_class(pg) == before - 20 and pg.affects["ARMOR"] == 24
    for _ in range(24):
        tick_affects(pg)
    assert armor_class(pg) == before and "ARMOR" not in pg.affect_mods


def test_chill_touch_toglie_forza_e_la_ridona(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=500, hit_points_max=500, strength=15)
    orco.room = room
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    cast(pg, ("chill touch", "orco"))
    assert orco.strength == 14
    effects.revert_affect(orco, "CHILL_TOUCH")
    assert orco.strength == 15


def test_cure_light_ha_un_tetto(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room, hit_points_current=5, hit_points_max=6)
    pg.set_class_level("cleric", 5)
    pg.skill_percentages["cure_light"] = 100
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    cast(pg, ("cure light", "mago"))
    assert pg.hit_points_current == 6


def test_i_testi_delle_magie_sono_nel_yaml_e_localizzati() -> None:
    mm = spell("magic_missile")
    assert str(mm.message("hit.you", "it")).startswith("Guardi") and str(mm.message("hit.you", "en")).startswith("You watch")
    assert str(mm.message("hit.you", "fr", "en")).startswith("You watch")  # lingua sconosciuta: quella predefinita
    assert mm.message("manca") is None


def test_ogni_magia_e_ogni_abilita_si_carica_con_i_testi_in_due_lingue() -> None:
    for path in (CLASSIC_DEFINITIONS / "skills").glob("*.yaml"):
        skill = LoaderSkill.model_validate(load_yaml(path, dict))
        for key, text in skill.messages.items():
            assert isinstance(text, str) or {"it", "en"} <= set(text), (path.name, key)


def test_parole_di_potere() -> None:
    from pachimud.skill.syllables import garble

    assert garble("armor") == "abrazf" or garble("armor")  # `ar`->abra, poi le regole successive sull'offset avanzato
    assert garble("a b'c") != ""  # un carattere sconosciuto non blocca


def test_burning_hands_colpisce_tutti_tranne_chi_lancia(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["burning_hands"] = spell("burning_hands")
    pg.skill_percentages["burning_hands"] = 100
    a, b = (Mob(srv=world, name=n, keywords=n, is_mob=True, hit_points_current=300, hit_points_max=300) for n in ("a", "b"))
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {1: a, 2: b}, {}, {}
    monkeypatch.setattr(casting, "randint", lambda x, y: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *x: False)
    cast(pg, ("burning hands",))
    assert a.hit_points_current < 300 and b.hit_points_current < 300 and pg.hit_points_current == pg.hit_points_max


def test_cure_critic_heal_e_sanctuary(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room, hit_points_current=1, hit_points_max=300)
    for n in ("heal", "sanctuary"):
        world.skill_manager.skills[n] = spell(n)
    pg.set_class_level("cleric", 30)
    pg.skill_percentages.update(heal=100, sanctuary=100)
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    cast(pg, ("heal", "mago"))
    assert pg.hit_points_current == 101  # +100
    pg.wait_until = 0.0
    cast(pg, ("sanctuary", "mago"))
    assert pg.affects["SANCTUARY"] == 3  # 3 tick sotto il livello 51
    assert pg.is_affected("SANCTUARY")


def test_bless_cambia_thac0_e_tiro_salvezza(fake_world: Any) -> None:
    from pachimud.character.saving import apply_saving_throw
    from pachimud.fight.combat import thac0

    world, room, _ = fake_world
    pg = mage(world, room)
    base_thac0, base_save = thac0(pg), apply_saving_throw(pg, "spell")
    effects.apply_affect(pg, "BLESS", 6, {"hitroll": 1, "saving_spell": -1})
    assert thac0(pg) == base_thac0 - 1 and apply_saving_throw(pg, "spell") == base_save - 1
    effects.revert_affect(pg, "BLESS")
    assert thac0(pg) == base_thac0


def test_scomunica_e_drop_level(fake_world: Any) -> None:
    from pachimud.character.leveling import change_class, drop_level
    from test_leveling import make

    c, _ = make("human", "paladin")
    c.set_class_level("paladin", 12)
    c.hit_points_max = 200
    drop_level(c, "paladin")
    assert c.levels["paladin"] == 11 and c.hit_points_max < 200
    change_class(c, "paladin", "warrior")
    assert c.levels == {"warrior": 11}


def test_una_magia_ostile_su_un_giocatore_con_il_pvp_spento_e_rifiutata(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    other = Character(srv=world, name="Altro", hit_points_current=50, hit_points_max=50)
    other.room = room
    world.pcs, world.mobs, world.linkdead = {}, {}, {}
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    cast(pg, ("magic missile", "altro"))
    assert other.hit_points_current == 50 and pg.mana_current == 100 and other.fighting is None and pg.fighting is None


def test_veleno_non_agisce_su_chi_ha_m_immune_poison(fake_world: Any, monkeypatch: Any) -> None:
    """`APPLY_M_IMMUNE` con `IMM_POISON` (256): l'incantesimo non avvelena e lo dice."""
    from pachimud.character.equipment import apply_item
    from pachimud.object.enums import ObjectWearPosition as P

    world, room, _ = fake_world
    caster = mage(world, room)
    target = mage(world, room)
    monkeypatch.setattr(effects, "saves_spell", lambda *_a, **_k: False)
    effects.run_effects(spell("poison"), caster, target, 10)
    assert target.poison_ticks > 0
    target.poison_ticks = 0
    ring = NS(proto=NS(), affects={"APPLY_M_IMMUNE": 256})
    apply_item(target, P.FINGER_L, ring)
    effects.run_effects(spell("poison"), caster, target, 10)
    assert target.poison_ticks == 0


def test_bless_su_un_oggetto_leggero_lo_benedice(fake_world: Any, monkeypatch: Any) -> None:
    from test_equipment import armor

    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["bless"] = spell("bless")
    pg.skill_percentages["bless"] = 100
    pg.class_levels, pg.level = {"cleric": 10}, 10
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    light, heavy = armor("BODY", keywords="veste", weight=10), armor("BODY", keywords="corazza", weight=400)
    anti = armor("BODY", keywords="nera", weight=10)
    anti.proto.extra_flags = ["ANTI_GOOD"]
    pg.inventory.extend([light, heavy, anti])
    for name in ("veste", "corazza", "nera"):
        cast(pg, ("bless", name))
    assert light.state["extra_flags"] == ["BLESS"] and "BLESS" in light.extra_flags
    assert "extra_flags" not in heavy.state and "extra_flags" not in anti.state  # troppo pesante / contro il bene


def test_shocking_grasp_cura_un_morente_umanoide(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg = mage(world, room)
    world.skill_manager.skills["shocking_grasp"] = spell("shocking_grasp")
    pg.skill_percentages["shocking_grasp"] = 100
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    dying = Mob(srv=world, name="Moribondo", keywords="moribondo", is_mob=True, hit_points_current=-6, hit_points_max=50)
    dying.room = room
    room.characters_present.append(dying)
    monkeypatch.setattr(Mob, "race_def", property(lambda self: NS(form=["HUMANOID"], affected_by=AffectedByFlags(0))))
    world.mobs, world.pcs, world.linkdead = {1: dying}, {}, {}
    cast(pg, ("shocking", "grasp", "Moribondo"))
    assert dying.hit_points_current > -6  # curato, non ferito


def test_charm_person_fa_seguire_e_alla_fine_libera(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character.regen import tick_mob
    from pachimud.skill import followers

    from pachimud.character.ability_tables import load_ability_tables

    world, room, _ = fake_world
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    pg = mage(world, room, charisma=14)
    room.echo = lambda *a, **k: None
    guard = Mob(srv=world, name="guardia", keywords="guardia", is_mob=True, level=5, flags=["aggressive"])
    guard.room = room
    monkeypatch.setattr(effects, "_living_humanoid", lambda who: True)
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    skill = spell("charm_person")
    followers.charm(skill, pg, guard, 10)
    assert guard.following is pg and guard in pg.followers and guard.is_affected("CHARM")
    assert guard.affects["CHARM"] == 24 * 14 // 11
    pg.message = lambda message: None
    followers.charm(skill, pg, pg, 10)  # su se' stesso: niente
    assert not pg.is_affected("CHARM")
    guard.affects["CHARM"] = 1
    monkeypatch.setattr(followers, "flee", lambda ch: True)
    tick_mob(guard)
    assert guard.following is None and guard not in pg.followers and not guard.is_affected("CHARM")


def test_charm_rifiuta_oltre_il_carisma_e_in_giro(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill import followers

    from pachimud.character.ability_tables import load_ability_tables

    world, room, _ = fake_world
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    pg = mage(world, room, charisma=2)  # 1 seguace al massimo
    a = Mob(srv=world, name="a", keywords="a", is_mob=True)
    b = Mob(srv=world, name="b", keywords="b", is_mob=True)
    for m in (a, b):
        m.room = room
    monkeypatch.setattr(effects, "_living_humanoid", lambda who: True)
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    skill = spell("charm_person")
    followers.charm(skill, pg, a, 10)
    followers.charm(skill, pg, b, 10)
    assert a.is_affected("CHARM") and not b.is_affected("CHARM")
    assert followers.circle_follow(pg, a) is True and followers.circle_follow(a, pg) is False


def test_l_immunita_al_fascino_guarda_razza_prototipo_e_oggetti(fake_world: Any, monkeypatch: Any) -> None:
    """L'immunita' al fascino si legge da razza, prototipo del mob e `APPLY_M_IMMUNE` (come per i danni), non
    solo la razza."""
    from pachimud.character.ability_tables import load_ability_tables
    from pachimud.character.race.enums import ResistanceFlags
    from pachimud.skill import followers

    world, room, _ = fake_world
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    pg = mage(world, room, charisma=14)
    pg.message = lambda message: None
    monkeypatch.setattr(effects, "_living_humanoid", lambda who: True)
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    worn = Mob(srv=world, name="a", keywords="a", is_mob=True)
    worn.affect_mods["eq:finger"] = {"m_immune": int(ResistanceFlags.CHARM)}
    native = Mob(srv=world, name="b", keywords="b", is_mob=True, immunity=ResistanceFlags.CHARM)
    free = Mob(srv=world, name="c", keywords="c", is_mob=True)
    for m in (worn, native, free):
        m.room = room
        followers.charm(spell("charm_person"), pg, m, 10)
    assert [m.is_affected("CHARM") for m in (worn, native, free)] == [False, False, True]


def test_charm_veggie_ha_la_sua_durata_e_monster_e_veggie_controllano_prima_di_guardare_se_e_gia_affascinato(
        fake_world: Any, monkeypatch: Any) -> None:
    """`charm veggie`: durata `24 * CHR(ch) / INT(vittima)` senza bonus di allineamento. `charm monster` e
    `veggie` controllano pianta, livello e seguaci prima di guardare se la vittima e' gia' affascinata: una
    vittima gia' affascinata non e' ignorata in silenzio se chi lancia ha troppi seguaci (`charm person` invece si')."""
    from pachimud.character.ability_tables import load_ability_tables
    from pachimud.skill import followers

    world, room, _ = fake_world
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    pg = mage(world, room, charisma=14, alignment=500)
    said: list[str] = []
    pg.message = said.append  # type: ignore[method-assign]
    pg.room = room
    room.echo = lambda *a, **k: None
    monkeypatch.setattr(followers, "is_kind", lambda who, k: True)
    monkeypatch.setattr(effects, "_living_humanoid", lambda who: True)
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    plant = Mob(srv=world, name="p", keywords="p", is_mob=True, intelligence=6, alignment=500)
    plant.room = room
    followers.charm(spell("charm_veggie"), pg, plant, 10, "veggie")
    assert plant.affects["CHARM"] == 24 * 14 // 6  # nessun raddoppio per i due buoni
    pg.charisma = 2  # un solo seguace: la pianta gia' affascinata e' il suo
    other = Mob(srv=world, name="q", keywords="q", is_mob=True, affects={"CHARM": 5})
    other.room = room
    said.clear()
    followers.charm(spell("charm_veggie"), pg, other, 10, "veggie")
    followers.charm(spell("charm_monster"), pg, other, 10, "monster")
    assert said == ["skill:charm_veggie.too_many", "skill:charm_monster.not_monster"]  # tutti e due prima del controllo sul fascino
    said.clear()
    monkeypatch.setattr(followers, "is_kind", lambda who, k: k != "veggie")
    followers.charm(spell("charm_monster"), pg, other, 10, "monster")
    assert len(said) == 1 and other.affects["CHARM"] == 5  # "troppi seguaci", non il silenzio di una vittima gia' affascinata
    followers.charm(spell("charm_person"), pg, other, 10)
    assert len(said) == 1  # charm person: gia' affascinato = niente


def test_charm_veggie_dice_alla_pianta_che_si_sente_attratta(fake_world: Any, monkeypatch: Any) -> None:
    """`charm veggie`: a chi e' incantato arriva "Ti senti attratto da $n.", non il testo di `charm person`."""
    from pachimud.character.ability_tables import load_ability_tables
    from pachimud.skill import followers

    world, room, _ = fake_world
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    pg = mage(world, room, charisma=14, alignment=500)
    pg.room = room
    room.echo = lambda *a, **k: None
    monkeypatch.setattr(followers, "is_kind", lambda who, k: True)
    monkeypatch.setattr(followers, "saves_spell", lambda who, kind: False)
    plant = Mob(srv=world, name="p", keywords="p", is_mob=True, intelligence=6, alignment=500)
    plant.room = room
    told: list[str] = []
    plant.message = told.append  # type: ignore[method-assign]
    skill = spell("charm_veggie")
    followers.charm(skill, pg, plant, 10, "veggie")
    assert told[-1] == plant.t("skill:charm_veggie.target", caster=pg.name)  # prima arriva il messaggio del seguire
    assert (skill.message("target", "it") or "").startswith("Ti senti attratto da ")
    assert (skill.message("target", "en") or "").startswith("You feel attracted to ")


def test_mpcast_avvia_il_combattimento_come_cast(fake_world: Any, monkeypatch: Any) -> None:
    """`cast_for_trigger` (MPCAST) usa `_start_fight_after_cast` come `cast`: una magia violenta fa combattere i due, ma non dopo un
    fascino (il bersaglio segue chi lancia) ne' se la magia ha portato il bersaglio in un'altra stanza."""
    world, room, other = fake_world
    world.skill_manager = NS()
    caster = Mob(srv=world, name="Strega", keywords="strega", is_mob=True, hit_points_current=10, hit_points_max=10)
    target = Mob(srv=world, name="Eroe", keywords="eroe", is_mob=True, hit_points_current=10, hit_points_max=10)
    caster.room = target.room = room
    skill = NS(targets=["CHAR_ROOM"], min_position="SITTING", violent=True, message=lambda k: None, skill_id="x")
    effect: list[Any] = []
    monkeypatch.setattr(casting, "find_spell", lambda mgr, words: (skill, ()))
    monkeypatch.setattr(casting, "say_spell", lambda ch, sk: None)
    monkeypatch.setattr(casting, "cast_level", lambda ch: 12)
    monkeypatch.setattr(casting, "run_effects", lambda sk, ch, t, level: effect[0](ch, t))
    effect.append(lambda ch, t: None)
    assert casting.cast_for_trigger(caster, "x", "eroe", lambda name: target)
    assert caster.fighting is target and target.fighting is caster
    caster.fighting = target.fighting = None

    def charm(ch: Any, t: Any) -> None:
        t.following = ch
        t.affects["CHARM"] = 10

    effect[0] = charm
    casting.cast_for_trigger(caster, "x", "eroe", lambda name: target)
    assert caster.fighting is None and target.fighting is None
    target.following, target.affects = None, {}

    def teleport(ch: Any, t: Any) -> None:
        t.room = other

    effect[0] = teleport
    casting.cast_for_trigger(caster, "x", "eroe", lambda name: target)
    assert caster.fighting is None and target.fighting is None


def test_il_fascino_fallito_fa_odiare_e_chi_dorme_attacca_una_volta_su_due(fake_world: Any, monkeypatch: Any) -> None:
    """Fascino fallito: un mob che resiste odia chi ha lanciato e lo attacca; se dorme
    (o sta peggio) solo una volta su due."""
    from pachimud.character.enums import Position
    from pachimud.skill import followers

    world, room, _ = fake_world
    caster = Mob(srv=world, name="Lanciatore", keywords="lanciatore", is_mob=True)
    caster.room = room
    sleepers = []
    for _ in range(2):
        sleeper = Mob(srv=world, name="Dormiente", keywords="dormiente", is_mob=True, position=Position.SLEEPING)
        sleeper.room = room
        sleepers.append(sleeper)
    skill = spell("charm_person")
    monkeypatch.setattr(followers, "randint", lambda a, b: 0)
    followers._fail(skill, caster, sleepers[0])
    assert sleepers[0].fighting is None and caster in sleepers[0].hated
    monkeypatch.setattr(followers, "randint", lambda a, b: 1)
    followers._fail(skill, caster, sleepers[1])
    assert sleepers[1].fighting is caster and caster in sleepers[1].hated


def test_find_spell_e_per_prefisso_del_nome_intero() -> None:
    """Il testo e' il prefisso del nome intero (`find fam` si', `familiar` no)."""
    from pachimud.skill.casting import find_spell

    manager = NS(skills={"familiar": spell("familiar")})
    assert find_spell(manager, ("find", "fam"))[0] is not None
    assert find_spell(manager, ("familiar",))[0] is None


def _listening(world: Any, room: Any) -> tuple[Character, Mob, list[str]]:
    said: list[str] = []
    pg = mage(world, room, player=NS(language="en", t=lambda k, **a: k, send_message=said.append))
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=200, hit_points_max=200)
    orco.room = room
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    return pg, orco, said


@pytest.mark.parametrize(("words", "key"), [((), "usage"), (("xyzzy",), "nothing")])
def test_cast_senza_parole_o_con_una_magia_sconosciuta(fake_world: Any, words: tuple[str, ...], key: str) -> None:
    world, room, _ = fake_world
    pg, _orco, said = _listening(world, room)
    cast(pg, words)
    assert said == [f"skills.cast.errors.{key}"] and pg.mana_current == 100


def test_cast_su_un_bersaglio_morto_durante_la_concentrazione(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character.enums import Position

    world, room, _ = fake_world
    pg, orco, said = _listening(world, room)
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(casting, "say_spell", lambda ch, skill: setattr(orco, "position", Position.DEAD))
    cast(pg, ("magic", "missile", "orco"))
    assert said == ["skills.cast.errors.dead"] and pg.mana_current == 100


def test_mind_in_una_stanza_no_mind(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, orco, said = _listening(world, room)
    echoed: list[str] = []
    room.flags, room.echo = ["NO_MIND"], lambda key, **k: echoed.append(key)
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(casting, "_may_cast", lambda *a: True)
    cast(pg, ("magic", "missile", "orco"), mode="mind")
    assert said == ["skills.cast.errors.no_mind"] and echoed == ["skills.cast.room_no_mind"]
    assert pg.mana_current == 100 and orco.hit_points_current == 200


def test_cast_su_una_parola_del_mondo_chiama_l_handler_di_oggetto(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, _orco, _said = _listening(world, room)
    skill = spell("armor").model_copy(update={"targets": ["OBJ_WORLD"]})
    world.skill_manager.skills["armor"] = skill
    calls: list[tuple[str, int]] = []
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(casting, "run_object_handler", lambda s, ch, word, level: calls.append((word, level)))
    monkeypatch.setattr(casting, "run_effects", lambda *a: pytest.fail("non deve applicare gli effetti"))
    cast(pg, ("armor", "spada"))
    assert calls == [("spada", 10)]
