"""Magie di danno: singole, ad area e con handler Python (harm, pword kill, call lightning, earthquake, dispel)."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.character import Character
from pachimud.mob.mob import Mob
from pachimud.skill import builtin_handlers, casting, effects
from pachimud.skill.casting import cast
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS

NAMES = ("fireball", "earthquake", "harm", "pword_kill", "call_lightning", "dispel_evil", "dispel_good", "cause_light", "flamestrike")


def setup(world: Any, room: Any, level: int = 40, names: tuple[str, ...] = NAMES) -> tuple[Character, list[Mob]]:
    skills = {n: LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{n}.yaml", dict)) for n in names}
    world.skill_manager = NS(skills=skills, affect_skill=lambda n: None)
    pg = Character(srv=world, name="Mago", class_levels={"mage": level, "cleric": level}, level=level, mana_current=500, mana_max=500,  # type: ignore[arg-type]
                   skill_percentages={n: 100 for n in names})
    pg.room = room
    mobs = [Mob(srv=world, name=n, keywords=n, is_mob=True, hit_points_current=400, hit_points_max=400, level=10) for n in ("orco", "troll")]  # type: ignore[arg-type]
    for m in mobs:
        m.room = room
    world.mobs, world.pcs, world.linkdead = {1: mobs[0], 2: mobs[1]}, {}, {}
    return pg, mobs


def calm(monkeypatch: Any) -> None:
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    monkeypatch.setattr(builtin_handlers, "saves_spell", lambda *a: False)


def test_fireball_colpisce_i_nemici_e_non_il_gruppo(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, troll) = setup(world, room)
    calm(monkeypatch)
    leader: Any = pg
    troll.grouped = pg.grouped = True
    leader.followers.append(troll)
    troll.following = leader  # type: ignore[assignment]
    cast(pg, ("fireball",))
    assert orco.hit_points_current < 400 and troll.hit_points_current == 400 and pg.hit_points_current == pg.hit_points_max


def test_earthquake_ferisce_tutti_e_un_piccolo_viene_inghiottito(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, troll) = setup(world, room)
    troll.level = 3
    calm(monkeypatch)
    cast(pg, ("earthquake",))
    assert 0 < orco.hit_points_current < 400 and troll.is_dead  # `GetMaxLevel <= 4`: danno pari a dodici volte i punti massimi


def test_harm_porta_a_pochi_punti_ma_non_oltre_100(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, _) = setup(world, room)
    calm(monkeypatch)
    monkeypatch.setattr(builtin_handlers, "hit_or_miss", lambda *a, **k: True)
    cast(pg, ("harm", "orco"))
    assert orco.hit_points_current == 300  # 400 - 4 > 100: danno massimo 100
    orco.hit_points_current = 30
    cast(pg, ("harm", "orco"))
    assert 1 <= orco.hit_points_current <= 4 or orco.is_dead


def test_pword_kill_solo_sotto_la_soglia(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, troll) = setup(world, room, level=30)  # soglia 80 + 30 + 15 = 125
    calm(monkeypatch)
    troll.hit_points_max = troll.hit_points_current = 100
    cast(pg, ("power word kill", "orco"))
    assert orco.hit_points_current == 400  # troppo potente
    cast(pg, ("power word kill", "troll"))
    assert troll.is_dead


def test_call_lightning_vuole_il_cielo_piovoso(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.weather import Weather
    from pachimud.weather import state

    world, room, _ = fake_world
    pg, (orco, _) = setup(world, room, level=45)  # `call lightning`: chierico di livello 45
    calm(monkeypatch)
    room.flags, room.sector_type = [], 2
    weather = Weather()
    state.set_weather(weather)
    cast(pg, ("call lightning", "orco"))
    assert orco.hit_points_current == 400
    weather.sky = state.SKY_RAINING
    cast(pg, ("call lightning", "orco"))
    assert orco.hit_points_current < 400


def test_dispel_evil_scaccia_solo_gli_extra_planari(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, troll) = setup(world, room)
    calm(monkeypatch)
    pg.alignment = 500
    troll.race_id, troll.alignment, troll.experience = "demon", -500, 1000
    cast(pg, ("dispel evil", "orco"))
    assert not orco.is_dead and orco.room is room  # non e' extra-planare: ride
    gained: list[int] = []
    monkeypatch.setattr("pachimud.skill.builtin_handlers.gain_exp", lambda ch, n: gained.append(n))
    cast(pg, ("dispel evil", "troll"))
    assert troll.room.is_void and gained == [500]


BUFFS = ("haste", "slow", "silence", "infravision", "shield", "barkskin", "weakness", "feeblemind", "faerie_fire", "aid", "refresh",
         "second_wind", "slow_poison", "armor")


def test_haste_e_slow_cambiano_gli_attacchi(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.fight.combat import attacks_per_round

    world, room, _ = fake_world
    pg, (orco, _) = setup(world, room, names=BUFFS)
    calm(monkeypatch)
    base = attacks_per_round(pg)
    cast(pg, ("haste", "mago"))
    assert pg.affects["HASTE"] == 40 and attacks_per_round(pg) == base * 2
    cast(pg, ("haste", "mago"))  # gia' veloce: nessun secondo effetto
    assert pg.affects["HASTE"] == 40
    cast(pg, ("haste", "orco"))  # un mob non si accelera
    assert "HASTE" not in orco.affects
    cast(pg, ("slow", "orco"))
    assert orco.affects["SLOW"] == 40 and attacks_per_round(orco) == getattr(orco, "attacks", 1) / 2


def test_shield_barkskin_weakness_e_la_loro_fine(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character.regen import tick_affects
    from pachimud.fight.combat import armor_class

    world, room, _ = fake_world
    pg, (orco, _) = setup(world, room, names=BUFFS)
    calm(monkeypatch)
    pg.strength = 20
    before = armor_class(pg)
    cast(pg, ("shield", "mago"))
    assert armor_class(pg) == before - 10 and pg.affects["SHIELD"] == 48
    cast(pg, ("armor", "mago"))
    cast(pg, ("barkskin", "mago"))  # c'e' gia' armor: niente
    assert "BARKSKIN" not in pg.affects
    cast(pg, ("weakness", "mago"))
    assert pg.strength == 20 - 20 * 40 // 200 and pg.affects["WEAKNESS"] == 20
    for _ in range(20):
        tick_affects(pg)
    assert pg.strength == 20 and "WEAKNESS" not in pg.affect_mods


def test_feeblemind_toglie_intelligenza_aumenta_il_fallimento_e_dimentica(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.skill.casting import spell_fail_max

    world, room, _ = fake_world
    pg, _mobs = setup(world, room, names=BUFFS)
    calm(monkeypatch)
    pg.intelligence = 18
    pg.skill_percentages = {"feeblemind": 100}
    skill = world.skill_manager.skills["feeblemind"]
    cast(pg, ("feeblemind", "mago"))
    assert pg.intelligence == 13 and spell_fail_max(pg, skill) == 101 + 70
    assert pg.skill_percentages["feeblemind"] == 0  # l'unica abilita' conosciuta e' stata dimenticata


def test_aid_refresh_second_wind_infravision_e_slow_poison(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.character.light import sees_in_dark
    from pachimud.character.regen import poison_damage
    from pachimud.object.trap import apply_poison

    world, room, _ = fake_world
    pg, _mobs = setup(world, room, names=BUFFS)
    calm(monkeypatch)
    pg.hit_points_max, pg.hit_points_current, pg.move_max, pg.move_current = 200, 100, 300, 10
    cast(pg, ("aid", "mago"))
    assert pg.hit_points_current > 100 and pg.affects["AID"] == 10 and pg.affect_mods["AID"] == {"hitroll": 1}
    cast(pg, ("refresh", "mago"))
    assert pg.move_current >= 30  # almeno 20 di movimento
    move = pg.move_current
    cast(pg, ("second wind", "mago"))
    assert pg.move_current > move
    assert not sees_in_dark(pg)
    cast(pg, ("infravision", "mago"))
    assert sees_in_dark(pg) and pg.affects["INFRARED"] == 160
    pg.set_class_level("druid", 20)  # `slow poison`: druido (6), paladino o ranger (10)
    pg.skill_percentages["slow_poison"] = 100
    cast(pg, ("slow poison", "mago"))
    assert "SLOW_POISON" not in pg.affects  # non e' avvelenato
    apply_poison(pg, 10)
    base = poison_damage(pg)
    cast(pg, ("slow poison", "mago"))
    assert pg.affects["SLOW_POISON"] == 24 and poison_damage(pg) < base + 1 and poison_damage(pg) >= 1


def test_growth_raddoppia_i_punti_massimi_e_alla_fine_li_ridona(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, (orco, _) = setup(world, room, names=("animal_growth", "veggie_growth"))
    skill = world.skill_manager.skills["animal_growth"]
    orco.level, orco.hit_points_max, orco.hit_points_current = 5, 100, 100
    builtin_handlers.growth(skill, pg, orco, 40)  # un orco non e' un animale
    assert "ANIMAL_GROWTH" not in orco.affects
    orco.race_id = "wolf"
    builtin_handlers.growth(skill, pg, orco, 40)
    assert orco.hit_points_max == 200 and orco.is_affected("ANIMAL_GROWTH") and orco.affect_mods["ANIMAL_GROWTH"]["hitroll"] == 5
    builtin_handlers.growth(skill, pg, orco, 40)  # gia' cresciuto: niente di nuovo
    assert orco.hit_points_max == 200
    orco.hit_points_current = 200
    effects.revert_affect(orco, "ANIMAL_GROWTH")
    assert orco.hit_points_max == 100 and orco.hit_points_current == 100  # la vita non resta sopra il massimo
    orco.level = 30  # un bersaglio troppo forte (il doppio > livello di chi lancia)
    builtin_handlers.growth(skill, pg, orco, 40)
    assert "ANIMAL_GROWTH" not in orco.affects
    # le tre magie convivono (affect distinti) e `veggie growth` raddoppia anche il livello, per sempre
    orco.level, orco.race_id = 5, "veggie"
    builtin_handlers.growth(world.skill_manager.skills["veggie_growth"], pg, orco, 40)
    assert orco.hit_points_max == 200 and orco.level == 10 and "VEGGIE_GROWTH" in orco.affects


def test_living_humanoid_con_le_forme_delle_razze_reali() -> None:
    from pachimud.character.race.enums import FormFlags
    from pachimud.skill.effects import _living_humanoid

    def who(form: Any) -> Any:
        return NS(race_def=NS(form=form))

    assert _living_humanoid(who(FormFlags.HUMANOID)) and not _living_humanoid(who(FormFlags.HUMANOID | FormFlags.UNDEAD))
    assert not _living_humanoid(who(FormFlags.MAMMAL)) and _living_humanoid(who(["humanoid"]))
