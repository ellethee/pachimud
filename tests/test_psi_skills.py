"""I comandi psionici (canibalize, shield, adrenalize, blast, hypnotize, meditate...)."""

import importlib
from collections.abc import Iterator
from typing import Any

import pytest
from fakes import NS, command_yaml

from pachimud import registries
from pachimud.character.character import Character
from pachimud.character.classes.base_class import BaseClass
from pachimud.character.regen import tick_character
from pachimud.config.loader import load_yaml
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.extras import psionic as extension_module
from pachimud.mob.mob import Mob
from pachimud.skill.schema.loader_skill import LoaderSkill

IDS = ("canibalize", "psi_shield", "esp", "adrenalize", "psionic_blast", "hypnosis", "meditate", "flame_shroud", "doorway", "scry", "psi_portal", "psi_summon")


psi_skills: Any = None
"""Il modulo dei comandi (`extras/psionic/commands.py`), ricaricato dalla fixture a ogni test."""


@pytest.fixture(autouse=True)
def _extension(monkeypatch: Any, stock_classes: dict[str, Any]) -> Iterator[None]:
    """L'estensione accesa per il test (con alias e posizioni del suo YAML); i tiri di riuscita (`randint(1, 101)` contro la percentuale)
    falliscono 1 volta su 101 anche al 100%, e qui sono sempre il minimo. A fine test i registri tornano come prima."""
    global psi_skills
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.psionic.powers"))
    psi_skills = importlib.reload(importlib.import_module("pachimud.extras.psionic.commands"))
    monkeypatch.setattr(psi_skills, "randint", lambda a, b: 1)
    stock_classes["psi"] = BaseClass.load_from_yaml(extension_module.definitions_path / "classes" / "psi.yaml")  # la classe dell'estensione
    with command_yaml(extension_module):
        yield
    del stock_classes["psi"]
    registries.restore(snap)


def psionist(world: Any, room: Any, classes: dict[str, int] | None = None, **kw: Any) -> tuple[Character, list[str]]:
    world.skill_manager = NS(skills={n: LoaderSkill.model_validate(load_yaml(extension_module.definitions_path / "skills" / f"{n}.yaml", dict)) for n in IDS},
                             affect_skill=lambda n: None)
    lines: list[str] = []
    player = NS(t=lambda key, **kw: key, send_message=lines.append, tell=lambda *ls: lines.extend(ls), writelines=lines.extend, write=lines.append, show_room=lambda **_: None)
    pg = Character(srv=world, name="Psi", class_levels=classes or {"psi": 30}, level=30, mana_current=100, mana_max=300, hit_points_current=100,
                   hit_points_max=100, skill_percentages={n: 100 for n in IDS}, player=player, **kw)
    pg.room = room
    return pg, lines


def test_senza_la_classe_psionica_nessuna_abilita(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room, {"warrior": 20})
    for cmd in (psi_skills.canibalize_cmd, psi_skills.shield_cmd, psi_skills.esp_cmd, psi_skills.flame_cmd):
        cmd(pg, "10")
        assert lines[-1].endswith(".no_psi")


def test_canibalize_converte_punti_ferita_in_mana_al_doppio(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    psi_skills.canibalize_cmd(pg, "20")
    assert (pg.hit_points_current, pg.mana_current) == (80, 140) and pg.wait_until > 0
    pg.wait_until = 0
    psi_skills.canibalize_cmd(pg, "x")
    assert lines[-1] == "skill:canibalize.number"
    pg.wait_until = 0
    psi_skills.canibalize_cmd(pg, "500")
    assert lines[-1] == "skill:canibalize.stamina"


def test_shield_esp_e_flame_applicano_gli_effetti_e_non_si_ripetono(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    psi_skills.shield_cmd(pg)
    assert pg.affects["PSI_SHIELD"] == 30 and pg.affect_mods["PSI_SHIELD"] == {"ac": -30} and pg.mana_current == 90
    pg.wait_until = 0
    psi_skills.shield_cmd(pg)
    assert lines[-1] == "skill:psi_shield.already"
    pg.wait_until = 0
    psi_skills.esp_cmd(pg)
    assert pg.affects["ESP"] == 15
    pg.wait_until = 0
    psi_skills.flame_cmd(pg)
    assert pg.affects["FIRESHIELD"] == 16 and pg.mana_current == 90 - 10 - 40


def test_i_numeri_dei_comandi_psionici_stanno_nei_params_delle_abilita(fake_world: Any) -> None:
    """Costi, attese, durate e margini non sono nel codice: cambiando il `params:` del YAML cambiano i comandi."""
    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    skills = world.skill_manager.skills
    skills["psi_shield"].params.update(mana=33, ac_step=7, level_step=5)
    skills["esp"].params.update(duration_divisor=3)
    skills["flame_shroud"].params.update(duration=20, level_step=10)
    skills["canibalize"].params.update(mana_per_hp=3)
    skills["meditate"].params.update(duration=4)
    psi_skills.shield_cmd(pg)
    assert pg.mana_current == 100 - 33 and pg.affect_mods["PSI_SHIELD"] == {"ac": -42}  # 30 // 5 = 6 scatti da 7
    pg.wait_until = 0
    psi_skills.esp_cmd(pg)
    assert pg.affects["ESP"] == 10
    pg.wait_until = 0
    psi_skills.flame_cmd(pg)
    assert pg.affects["FIRESHIELD"] == 23
    pg.wait_until = 0
    pg.mana_current = 0
    psi_skills.canibalize_cmd(pg, "20")
    assert pg.mana_current == 60
    pg.wait_until = 0
    psi_skills.meditate_cmd(pg)
    assert pg.affects["MEDITATE"] == 4


def test_ogni_abilita_psionica_con_numeri_li_dichiara_nei_params() -> None:
    """Le chiavi che i comandi leggono con `skill_param` esistono nel YAML: senza, il comando solleverebbe `KeyError`."""
    attese = {"doorway": {"mana", "fail_mana", "fail_wait", "wait"}, "psi_portal": {"mana", "fail_mana", "fail_wait", "wait"},
              "psi_summon": {"mana", "fail_mana", "fail_wait", "wait"}, "aura_sight": {"mana", "fail_mana", "fail_wait", "wait"},
              "great_sight": {"mana", "fail_mana", "fail_wait", "wait"}, "scry": {"mana", "fail_mana", "fail_wait", "wait"},
              "psi_invisibility": {"mana", "fail_mana", "fail_wait", "wait"}, "cell_adjustment": {"heal", "exhausted_wait"},
              "psionic_blast": {"mana", "fail_mana", "fail_wait", "wait", "effect_ticks", "jelly_ticks"},
              "hypnosis": {"mana", "fail_mana", "fail_wait", "wait", "duration", "min_intelligence", "level_margin"}}
    for sid, keys in attese.items():
        skill = LoaderSkill.model_validate(load_yaml(extension_module.definitions_path / "skills" / f"{sid}.yaml", dict))
        assert keys <= set(skill.params), sid


def test_adrenalize_e_meditate(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    room.characters_present = [pg]
    pg.set_class_level("psi", 30)
    psi_skills.adrenalize_cmd(pg, "psi")
    assert pg.affect_mods["ADRENALIZE"] == {"hitroll": -4, "damroll": 4, "ac": 20} and pg.mana_current == 85
    pg.wait_until = 0
    psi_skills.meditate_cmd(pg)
    assert pg.affects["MEDITATE"] == 2 and pg.position.name == "RESTING"  # meditando si riposa
    before = pg.mana_current
    tick_character(pg)
    assert pg.mana_current >= before + 3


@pytest.mark.parametrize("position,fighting,kept", [("RESTING", False, True), ("SITTING", False, True), ("STANDING", False, False),
                                                    ("SLEEPING", False, False), ("RESTING", True, False)])
def test_alzarsi_dormire_o_combattere_interrompe_la_meditazione(fake_world: Any, position: str, fighting: bool, kept: bool) -> None:
    """Con `stand`, `sleep`, `flee` e in combattimento la meditazione si interrompe: niente piu' mana in piu' e l'effetto finisce."""
    from pachimud.character.enums import Position

    world, room, _ = fake_world
    pg, _ = psionist(world, room)  # 100 di mana su 300
    pg.affects["MEDITATE"] = 2
    pg.position = Position[position]
    pg.fighting = pg if fighting else None
    tick_character(pg)
    assert pg.is_affected("MEDITATE") is kept
    assert pg.mana_current == min(pg.mana_max, 100 + pg.mana_max // 10 * {"RESTING": 150, "SITTING": 125, "SLEEPING": 200}.get(position, 100) // 100
                                  + (3 if kept else 0))


def test_blast_la_potenza_dipende_dal_livello(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    pg.set_class_level("psi", 52)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=500, hit_points_max=500)
    orco.room = room
    room.characters_present = [pg, orco]
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    taken: list[int] = []
    monkeypatch.setattr(psi_skills, "damage", lambda c, v, d, s: taken.append(d))
    monkeypatch.setattr(psi_skills, "randint", lambda a, b: 1)
    psi_skills.blast_cmd(pg, "orco")
    assert taken == [0] and orco.is_affected("PARALYSIS") and pg.mana_current == 75  # livello 52: potenza 14, cervello in gelatina
    pg.set_class_level("psi", 8)
    orco.affects.clear()
    pg.wait_until = 0
    psi_skills.blast_cmd(pg, "orco")
    assert taken[-1] == 1  # livello 8: potenza 4, `number(4, 16)` (mockato: 1)


def test_blast_toglie_precisione_anche_a_chi_non_ha_effetti_attivi(fake_world: Any, monkeypatch: Any) -> None:
    """`blast`, potenza 9: -5 al colpire se il bonus al colpire della vittima e' sopra -50, che abbia o no altri effetti."""
    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    pg.set_class_level("psi", 35)  # potenza 9
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, level=1, hit_points_current=500, hit_points_max=500)
    orco.room = room
    room.characters_present = [pg, orco]
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    monkeypatch.setattr(psi_skills, "damage", lambda *a: None)
    psi_skills.blast_cmd(pg, "orco")
    assert orco.affect_mods.get("PSIONIC_BLAST") == {"hitroll": -5}


def test_hypnotize_fa_seguire_la_creatura(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=50, hit_points_max=50, intelligence=12)
    orco.room = room
    room.characters_present = [pg, orco]
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    monkeypatch.setattr(psi_skills, "saves_spell", lambda *a: False)
    psi_skills.hypnotize_cmd(pg, "orco")
    assert orco.is_affected("CHARM") and orco.following is pg and orco.affects["CHARM"] == 36 and pg.mana_current == 75


@pytest.mark.parametrize("extra", [{"weapon_immunity": 0}, {"flags": ["IMMORTAL"]}])
def test_hypnotize_non_vale_sugli_immuni_alle_armi_ne_sui_mob_immortali(fake_world: Any, monkeypatch: Any, extra: dict[str, Any]) -> None:
    """`hypnotize`: l'immunita' alle armi e il mob immortale fanno fallire l'ipnosi (25 di mana spesi) come l'immunita' al fascino."""
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=50, hit_points_max=50, intelligence=12)
    for key, value in extra.items():
        setattr(orco, key, value)
    orco.room = room
    room.characters_present = [pg, orco]
    world.mobs, world.pcs, world.linkdead = {1: orco}, {}, {}
    monkeypatch.setattr(psi_skills, "saves_spell", lambda *a: False)
    psi_skills.hypnotize_cmd(pg, "orco")
    assert not orco.is_affected("CHARM") and orco.following is None and pg.mana_current == 75
    assert "skill:hypnosis.resist" in lines


def test_blast_e_hypnotize_non_toccano_chi_non_si_puo_combattere(fake_world: Any, monkeypatch: Any) -> None:
    """Come `cast` e `kill` (`fight.no_pk`): senza PK un altro giocatore non si paralizza con `blast` ne' si ipnotizza."""
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    pg.set_class_level("psi", 52)  # potenza 14: paralisi per 100 tick
    world.nokill = True
    other = Character(srv=world, name="Beta", class_levels={"mage": 20}, level=20, hit_points_current=50, hit_points_max=50, intelligence=12)
    other.room = room
    room.characters_present = [pg, other]
    world.mobs, world.pcs, world.linkdead = {}, {}, {}
    monkeypatch.setattr(psi_skills, "saves_spell", lambda *a: False)
    psi_skills.blast_cmd(pg, "Beta")
    assert lines[-1] == "fight.no_pk" and not other.is_affected("PARALYSIS") and pg.mana_current == 100
    psi_skills.hypnotize_cmd(pg, "Beta")
    assert lines[-1] == "fight.no_pk" and not other.is_affected("CHARM") and other.following is None and pg.mana_current == 100


def test_meditate_non_con_la_fame_ne_due_volte(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    room.characters_present = [pg]
    pg.hunger = 0
    psi_skills.meditate_cmd(pg)
    assert lines[-1] == "skill:meditate.needs" and not pg.is_affected("MEDITATE")
    pg.hunger, pg.wait_until = 10, 0
    psi_skills.meditate_cmd(pg)
    pg.wait_until = 0
    psi_skills.meditate_cmd(pg)
    assert lines[-1] == "skill:meditate.already"


def test_noportal_blocca_doorway_e_portal_psionici(fake_world: Any, monkeypatch: Any) -> None:
    world, room, room2 = fake_world
    pg, lines = psionist(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, level=5)
    orco.room = room2
    monkeypatch.setattr(psi_skills, "_world_target", lambda ch, sid, words: orco)
    world.noportal = True
    for cmd in (psi_skills.doorway_cmd, psi_skills.psi_portal_cmd):
        pg.wait_until = 0
        cmd(pg, "orco")
        assert lines[-1].endswith(".fuzzy") and pg.mana_current == 100 and pg.room is room
    world.noportal = False
    pg.wait_until = 0
    psi_skills.doorway_cmd(pg, "orco")
    assert pg.room is room2  # senza `noportal` il portale si apre


def test_nosummon_blocca_summon_psionico_e_incantesimo(fake_world: Any, monkeypatch: Any) -> None:
    """`SYS_NOSUMMON`: la nebbia magica blocca sia `summon` psionico sia l'incantesimo."""
    from pachimud.skill.handlers import run_handler

    world, room, room2 = fake_world
    for r in (room, room2):
        r.flags, r.sector_type = [], 2
    pg, lines = psionist(world, room)
    orco = Mob(srv=world, name="orco", keywords="orco", is_mob=True, level=5, hit_points_max=5, hit_points_current=5)
    orco.room = room2
    monkeypatch.setattr(psi_skills, "_world_target", lambda ch, sid, words: orco)
    world.nosummon = True
    psi_skills.psi_summon_cmd(pg, "orco")
    assert lines[-1] == "skill:psi_summon.mist" and pg.mana_current == 100 and orco.room is room2
    world.rooms = {1: room, 2: room2}
    lines.clear()
    mage = LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / "summon.yaml", dict))
    run_handler(mage, pg, orco, 30)
    assert "skill:summon.mist" in lines and orco.room is room2
    world.nosummon = False
    monkeypatch.setattr(psi_skills, "saves_spell", lambda *a, **k: False)  # il tiro salvezza del mob e' casuale
    pg.wait_until = 0
    psi_skills.psi_summon_cmd(pg, "orco")
    assert orco.room is room  # senza `nosummon` l'evocazione riesce


def test_noportal_e_noastral_sono_interruttori_per_gli_immortali() -> None:
    from pachimud.command.registry import COMMANDS

    noastral, noportal, nosummon = COMMANDS["noastral"], COMMANDS["noportal"], COMMANDS["nosummon"]  # dichiarati in YAML (`type: toggle`, `scope: server`)

    said: list[str] = []
    srv = NS()

    def admin(level: int) -> NS:
        return NS(name="Bo", level=level, player=NS(), srv=srv, message=said.append, t=lambda key, **kw: key, levels={})

    noportal(admin(50))
    assert said == ["errors.level_required"] and not getattr(srv, "noportal", False)
    said.clear()
    noportal(admin(51))
    noastral(admin(51))
    assert srv.noportal and srv.noastral and said == ["commands.admin.noportal.player.on", "commands.admin.noastral.player.on"]
    noportal(admin(51))
    assert not srv.noportal and srv.noastral
    nosummon(admin(51))
    assert srv.nosummon


def test_esp_fa_capire_ogni_lingua(fake_world: Any) -> None:
    from pachimud.character.speech import always_understands, understands

    world, room, _ = fake_world
    listener, _ = psionist(world, room)
    speaker = Mob(srv=world, name="orco", keywords="orco", is_mob=True)
    speaker.speaks = "orcish"
    listener.skill_percentages["lang_orcish"] = 0
    assert not always_understands(listener, speaker)
    listener.affects["ESP"] = 5
    assert always_understands(listener, speaker) and understands(listener, speaker, "parole parole parole")
