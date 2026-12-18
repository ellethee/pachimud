"""Magie avanzate: valuta, intralcia, ragnatela, folata di vento, dardo di luce, melma verde, nebbia fatata,
banchetto degli eroi, controlla tempo, ventriloquo, comprendere lingue, invisibilita' agli animali, conoscenza idiomi."""

from fakes import NS
from typing import Any

import pytest
from pydantic import ValidationError

from pachimud.character import look
from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.speech import language_tag
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.mob.mob import Mob
from pachimud.skill import advanced_spells as cs
from pachimud.skill import builtin_handlers
from pachimud.skill.effects import run_effects
from pachimud.skill.handlers import CAST_REST
from pachimud.skill.schema.loader_skill import LoaderSkill
from pachimud.weather import Weather, set_weather
from pachimud.zone.room.enums import SectorType
from pachimud.zone.room.room import can_see


def spell(name: str) -> LoaderSkill:
    """La skill di serie `name`."""
    path = CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml"
    if not path.exists():  # le magie del Necromante stanno nell'estensione
        path = PACKAGED_DEFINITIONS.parent / "extras" / "necromancer" / "definitions" / "skills" / f"{name}.yaml"
    return LoaderSkill.model_validate(load_yaml(path, dict))


def two(world: Any, room: Any) -> tuple[Character, Character]:
    """Due personaggi di livello 30 nella stanza del mondo finto."""
    a = Character(srv=world, name="Alfa", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    b = Character(srv=world, name="Beta", class_levels={"mage": 30}, level=30, hit_points_current=200, hit_points_max=200)
    a.room = b.room = room
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    world.nokill = False
    world.cfg = NS(pvp=True)
    return a, b


def test_i_livelli_per_classe(fake_world: Any) -> None:
    """Ogni magia ha i suoi livelli per classe."""
    assert spell("web").levels == {"mage": 11} and spell("entangle").levels == {"druid": 16}
    assert spell("comprehend_languages").levels == {"mage": 1, "cleric": 3}
    assert spell("appraise_undead").levels == {"necromancer": 9} and spell("sending").levels["ranger"] == 1
    assert spell("faerie_fog").levels == {"druid": 10, "cleric": 11, "mage": 16}


def test_comprendere_lingue_da_l_effetto_di_almeno_tre_tick(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    run_effects(spell("comprehend_languages"), a, b, 2)
    assert b.affects["COMP_LANGUAGES"] == 3


def test_valuta_cumulativa_per_livello(fake_world: Any) -> None:
    """Il livello di chi lancia sblocca le informazioni: razza sempre, esperienza da 6, livello da 11, punti ferita da 31."""
    world, room, _ = fake_world
    a, _ = two(world, room)
    said: list[str] = []
    a.tell = lambda *lines: said.extend(lines)
    a.t = lambda key, **kw: f"{key.split('.')[-1]}"
    mob = Mob(srv=world, name="orso", level=10, race_id="bear", is_mob=True, hit_points_current=50, hit_points_max=50)
    mob.room = room
    cs.appraise(spell("appraise_animals"), a, mob, 5)
    assert said == ["race"]
    said.clear()
    cs.appraise(spell("appraise_animals"), a, mob, 35)
    assert said == ["race", "exp", "level", "hp"]
    said.clear()
    cs.appraise(spell("appraise_undead"), a, mob, 35)  # un orso non e' un nonmorto
    assert said == []


def test_ragnatela_toglie_movimento_massimo_e_lo_rende(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    b.move_max = b.move_current = 100
    cs.web(spell("web"), a, b, 10)
    assert b.affects["WEB"] == 10 and b.move_max == 50
    from pachimud.skill.effects import revert_affect

    revert_affect(b, "WEB")
    assert b.move_max == 100


def test_intralcia_solo_in_foresta(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    room.flags = []
    room.sector_type = SectorType.CITY
    cs.entangle(spell("entangle"), a, b, 20)
    assert "PARALYSIS" not in b.affects
    room.sector_type = SectorType.FOREST
    cs.entangle(spell("entangle"), a, b, 20)
    assert b.affects["PARALYSIS"] == 1 and b.position == Position.STUNNED


def test_folata_di_vento_fa_cadere_chi_non_salva(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    b.position = Position.STANDING
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    cs.gust_of_wind(spell("gust_of_wind"), a, a, 20)
    assert b.position == Position.SITTING


def test_dardo_di_luce_e_melma_verde(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    b.alignment = 0
    cs.light_dart(spell("light_dart"), a, b, 10)
    assert b.hit_points_current == 200  # non e' malvagio
    b.alignment = -500
    cs.light_dart(spell("light_dart"), a, b, 10)
    assert b.hit_points_current < 200
    b.hit_points_current = 200
    cs.green_slime(spell("green_slime"), a, b, 26)
    assert b.hit_points_current == 180  # 200 / 10 = 20


def test_nebbia_fatata_svela_invisibili_e_nascosti(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    b.affects["INVISIBLE"] = 10
    b.hidden = True
    monkeypatch.setattr(cs, "saves_spell", lambda *_: True)
    cs.faerie_fog(spell("faerie_fog"), a, a, 20)
    assert "INVISIBLE" in b.affects and b.hidden  # salvo: svelato solo per un istante
    monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
    cs.faerie_fog(spell("faerie_fog"), a, a, 20)
    assert "INVISIBLE" not in b.affects and not b.hidden


def test_banchetto_degli_eroi_sazia_il_gruppo(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    a.hunger = a.thirst = 3
    a.move_current = 5
    cs.heroes_feast(spell("heroes_feast"), a, a, 24)
    assert a.hunger == a.thirst == 24 and a.move_current == a.move_max


def test_controlla_tempo_migliora_e_peggiora(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, _ = two(world, room)
    sent: list[Any] = []
    world.send_weather = sent.extend
    weather = Weather()
    set_weather(weather)
    monkeypatch.setattr(cs, "is_outside", lambda _room: True)
    token = CAST_REST.set(("worse",))
    try:
        cs.control_weather(spell("control_weather"), a, a, 26)
        assert weather.sky == 1
        CAST_REST.set(("meglio",))
        cs.control_weather(spell("control_weather"), a, a, 26)
        assert weather.sky == 0 and len(sent) == 2
        cs.control_weather(spell("control_weather"), a, a, 26)  # gia' sereno: nulla
        assert len(sent) == 2
    finally:
        CAST_REST.reset(token)
        set_weather(None)


def test_ventriloquo_riferisce_il_testo(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    heard: list[str] = []
    room.echo = lambda key, **kw: heard.append(key)
    token = CAST_REST.set(("beta", "uccidetemi", "!"))
    try:
        monkeypatch.setattr(cs, "saves_spell", lambda *_: False)
        cs.ventriloquate(spell("ventriloquate"), a, b, 10)
        monkeypatch.setattr(cs, "saves_spell", lambda *_: True)
        cs.ventriloquate(spell("ventriloquate"), a, b, 10)
    finally:
        CAST_REST.reset(token)
    assert heard == ["skill:ventriloquate.hear.fooled", "skill:ventriloquate.hear.safe"]


def test_invisibilita_agli_animali_e_conoscenza_idiomi(fake_world: Any) -> None:
    world, room, _ = fake_world
    a, b = two(world, room)
    a.affects["ANIMAL_INVIS"] = 24
    dog = Mob(srv=world, name="cane", level=3, race_id="dog", is_mob=True, hit_points_current=10, hit_points_max=10)
    dog.room = room
    assert not can_see(dog, a) and can_see(b, a)
    b.speaks = "elvish"
    assert language_tag(a, b) == ""
    a.skill_percentages["language_lore"] = 50
    assert language_tag(a, b) == " [elvish]"
    b.speaks = "common"
    assert language_tag(a, b) == ""


def test_una_crescita_nuova_si_definisce_solo_in_yaml(fake_world: Any) -> None:
    """Razza, effetto e durata vengono dal blocco `growth:`, e il `look` mostra l'aura senza conoscere il nome dell'effetto."""
    world, room, _ = fake_world
    a, _ = two(world, room)
    skill = LoaderSkill.model_validate({"skill_id": "dragon_growth", "name": "dragon growth", "handler": "growth", "affects": ["DRAGON_GROWTH"],
                                        "growth": {"races": ["dragon"], "duration": "3 * level", "checks": ["kind"]}})
    world.skill_manager = NS(skills={skill.skill_id: skill}, affect_skill=lambda n: None)
    mob = Mob(srv=world, name="drago", level=5, race_id="wolf", is_mob=True, hit_points_current=50, hit_points_max=50)
    mob.room = room
    viewer: Any = NS(srv=world, t=lambda key, **kw: key)
    builtin_handlers.growth(skill, a, mob, 10)
    assert "DRAGON_GROWTH" not in mob.affects and look._aura_lines(viewer, mob) == []
    mob.race_id = "dragon"
    builtin_handlers.growth(skill, a, mob, 10)
    assert mob.affects["DRAGON_GROWTH"] == 30 and look._aura_lines(viewer, mob) == ["room.aura.growth"]


@pytest.mark.parametrize("data", [
    {"handler": "appraise"},
    {"handler": "dispel"},
    {"handler": "growth", "growth": {}},
    {"appraise": {"kind": "draghi"}},
    {"appraise": {"kind": "animal", "races": ["wolf"]}},
    {"affects": ["X"], "growth": {"duration": "2 * livello"}},
])
def test_parametri_sbagliati_delle_famiglie_si_rifiutano(data: dict[str, Any]) -> None:
    """Blocco mancante, effetto mancante, categoria inesistente, filtro doppio, formula con nomi ignoti."""
    with pytest.raises(ValidationError):
        LoaderSkill.model_validate({"skill_id": "x", "name": "x", **data})
