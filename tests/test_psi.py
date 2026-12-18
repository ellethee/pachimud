"""I poteri psionici (`mind`): classe, tetti, effetti dei dati e degli handler."""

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
from pachimud.extras import psionic as extension_module
from pachimud.mob.mob import Mob
from pachimud.skill import casting, effects
from pachimud.skill.casting import cast
from pachimud.skill.handlers import CAST_REST
from pachimud.skill.schema.loader_skill import LoaderSkill

POWERS = ("mind_burn", "clairvoyance", "danger_sense", "disintegrate", "telekinesis", "levitation", "cell_adjustment", "chameleon",
          "psi_strength", "mind_over_body", "probability_travel", "psi_teleport", "mind_wipe", "psychic_crush", "tower_iron_will",
          "mindblank", "psychic_impersonation", "ultra_blast")


psi: Any = None
"""Il modulo dei poteri (`extras/psionic/powers.py`), ricaricato dalla fixture a ogni test."""


@pytest.fixture(autouse=True)
def _extension(stock_classes: dict[str, Any]) -> Iterator[None]:
    """L'estensione accesa per il test (poteri e comandi, con alias e posizioni del suo YAML); a fine test i registri tornano come prima."""
    global psi
    snap = registries.snapshot()
    psi = importlib.reload(importlib.import_module("pachimud.extras.psionic.powers"))
    importlib.reload(importlib.import_module("pachimud.extras.psionic.commands"))
    stock_classes["psi"] = BaseClass.load_from_yaml(extension_module.definitions_path / "classes" / "psi.yaml")  # la classe dell'estensione
    with command_yaml(extension_module):
        yield
    del stock_classes["psi"]
    registries.restore(snap)


def power(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(extension_module.definitions_path / "skills" / f"{name}.yaml", dict))


def psionist(world: Any, room: Any, level: int = 40, classes: dict[str, int] | None = None) -> tuple[Character, list[str]]:
    world.skill_manager = NS(skills={n: power(n) for n in POWERS}, affect_skill=lambda n: None)
    lines: list[str] = []
    player = NS(t=lambda key, **kw: key, send_message=lines.append, tell=lambda *ls: lines.extend(ls), writelines=lines.extend,
                write=lines.append)
    pg = Character(srv=world, name="Psi", class_levels=classes or {"psi": level}, level=level, mana_current=500, mana_max=500,
                   skill_percentages={n: 100 for n in POWERS}, player=player, hit_points_current=100, hit_points_max=200)
    pg.room = room
    return pg, lines


def mob(world: Any, room: Any, hp: int = 1000, **kw: Any) -> Mob:
    m = Mob(srv=world, name="orco", keywords="orco", is_mob=True, hit_points_current=hp, hit_points_max=hp, **kw)
    m.room = room
    world.mobs, world.pcs, world.linkdead = {1: m}, {}, {}
    return m


def test_i_diciotto_poteri_sono_dati_validi_solo_per_gli_psionici() -> None:
    for name in POWERS:
        skill = power(name)
        assert list(skill.levels) == ["psi"] and skill.min_position == "FIGHTING" and skill.skill_id == name


def test_mind_solo_per_gli_psionici_puri_e_cast_non_vale_per_loro(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room, classes={"psi": 20, "thief": 5})
    cast(pg, ("mind", "burn"), mode="mind")
    assert lines[-1] == "skills.cast.errors.not_psi"
    pure, lines = psionist(world, room)
    cast(pure, ("mind", "burn"))
    assert lines[-1] == "skills.cast.errors.use_mind"


def test_mind_burn_brucia_tutti_tranne_il_gruppo_e_non_dice_parole(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    orco = mob(world, room)
    room.characters_present = [pg, orco]
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    said: list[str] = []
    monkeypatch.setattr(casting, "say_spell", lambda *a: said.append("said"))
    cast(pg, ("mind", "burn"), mode="mind")
    assert orco.hit_points_current < 1000 and said == [] and pg.mana_current < 500


def test_nessun_potere_violento_in_una_stanza_pacifica(fake_world: Any, monkeypatch: Any) -> None:
    """Lancio: `TAR_VIOLENT` e `check_peaceful` prima di cercare il bersaglio; i poteri non violenti restano."""
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    orco = mob(world, room)
    room.characters_present = [pg, orco]
    room.flags = ["peaceful"]
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    cast(pg, ("mind", "burn"), mode="mind")
    assert lines[-1] == "skills.cast.errors.peaceful" and orco.hit_points_current == 1000 and pg.mana_current == 500
    cast(pg, ("chameleon",), mode="mind")
    assert pg.hidden and pg.mana_current < 500


def test_check_peaceful_non_esenta_gli_immortali(fake_world: Any, monkeypatch: Any) -> None:
    """`check_peaceful` guarda solo la stanza: anche un immortale non lancia magie violente, non usa
    un'abilita' d'azione con `peaceful` ne' una bacchetta violenta in una stanza `PEACEFUL`."""
    from pachimud.command import declared
    from pachimud.command.magic_items import use_cmd
    from pachimud.object.enums import ObjectWearPosition
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import WandProto

    world, room, _ = fake_world
    god, lines = psionist(world, room, level=55)
    orco = mob(world, room)
    room.characters_present = [god, orco]
    room.flags = ["peaceful"]
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(effects, "saves_spell", lambda *a: False)
    cast(god, ("mind", "burn"), mode="mind")
    assert lines[-1] == "skills.cast.errors.peaceful" and orco.hit_points_current == 1000
    world.skill_manager.skills["spinta"] = LoaderSkill.model_validate(
        {"skill_id": "spinta", "kind": "skill", "name": "spinta", "action": {"peaceful": True, "roll": 1}})
    declared._skill("spinta", {"skill": "spinta"})(god, orco)
    assert lines[-1] == "fight.skill.peaceful"
    wand = Object(WandProto(vnum=9, keywords="bacchetta", short_description="b", long_description="x", object_type="WAND", level=10,
                            max_charges=2, charges=2, spell="mind_burn"))
    god.equipped[ObjectWearPosition.HOLD] = wand
    use_cmd(god, "bacchetta", "orco")
    assert lines[-1] == "commands.actions.use.errors.impolite" and wand.state.get("charges", 2) == 2


def test_psychic_crush_e_la_torre_di_volonta_di_ferro(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    orco = mob(world, room)
    taken: list[int] = []
    monkeypatch.setattr(psi, "damage", lambda c, v, d, s: taken.append(d))
    monkeypatch.setattr(psi, "roll", lambda n, d: 60)
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)
    psi.psychic_crush(power("psychic_crush"), pg, orco, 40)
    orco.affects["TOWER_IRON_WILL"] = 3
    psi.psychic_crush(power("psychic_crush"), pg, orco, 40)
    monkeypatch.setattr(psi, "saves_spell", lambda *a: True)
    psi.psychic_crush(power("psychic_crush"), pg, orco, 40)
    assert taken == [60 + 20, (60 + 20) // 2, 0]


def test_cell_adjustment_cura_100_e_lascia_esausti(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    psi.cell_adjustment(power("cell_adjustment"), pg, pg, 40)
    assert pg.hit_points_current == 200 and pg.position.name == "STUNNED" and pg.wait_until > 0
    pg.position = casting.Position.STANDING
    pg.hit_points_current = 10
    psi.cell_adjustment(power("cell_adjustment"), pg, pg, 60)
    assert pg.hit_points_current == 110


def test_psi_strength_chameleon_e_mind_over_body(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    base = pg.strength
    psi.psi_strength(power("psi_strength"), pg, pg, 10)
    assert 1 <= pg.strength - base <= 6 and pg.affects["PSI_STRENGTH"] == 20  # psionico: 1d6
    effects.revert_affect(pg, "PSI_STRENGTH")
    assert pg.strength == base
    psi.chameleon(power("chameleon"), pg, pg, 10)
    assert pg.hidden
    pg.hunger = pg.thirst = 10
    effects.apply_affect(pg, "MIND_OVER_BODY", 12, {})
    tick_character(pg)
    assert (pg.hunger, pg.thirst) == (10, 10)


def test_telekinesis_sposta_o_sbatte_a_terra(fake_world: Any, monkeypatch: Any) -> None:
    world, room, _ = fake_world
    pg, lines = psionist(world, room)
    orco = mob(world, room)
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)
    moved: list[str] = []
    monkeypatch.setattr(psi, "move", lambda c, d: moved.append(d))
    token = CAST_REST.set(("orco",))
    psi.telekinesis(power("telekinesis"), pg, orco, 40)  # niente direzione
    assert moved == [] and lines[-1] == "skill:telekinesis.direction"
    CAST_REST.set(("orco", "north"))
    psi.telekinesis(power("telekinesis"), pg, orco, 40)
    assert moved == ["north"]
    CAST_REST.reset(token)
    pg.fighting, orco.fighting = orco, pg  # chi gia' combatte resta seduto (`set_fighting` rimetterebbe in piedi gli altri)
    psi.telekinesis(power("telekinesis"), pg, orco, 40)
    assert orco.position.name == "SITTING"


def test_telekinesis_capisce_la_direzione_nella_lingua_del_giocatore(fake_world: Any, monkeypatch: Any) -> None:
    """Come `scan` e `shoot`: `mind 'telekinesis' orco nord` vale `north` per chi gioca in italiano."""
    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    italian = {"directions.north": "Nord", "directions.south": "Sud", "directions.east": "Est", "directions.west": "Ovest",
               "directions.up": "Su", "directions.down": "Giù"}
    pg.player.t = lambda key, **kw: italian.get(key, key)
    orco = mob(world, room)
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)
    moved: list[str] = []
    monkeypatch.setattr(psi, "move", lambda c, d: moved.append(d))
    token = CAST_REST.set(("orco", "nord"))
    psi.telekinesis(power("telekinesis"), pg, orco, 40)
    CAST_REST.set(("orco", "g"))
    psi.telekinesis(power("telekinesis"), pg, orco, 40)
    CAST_REST.reset(token)
    assert moved == ["north", "down"]


def test_chi_e_stato_spinto_in_un_altra_stanza_non_resta_in_combattimento(fake_world: Any, monkeypatch: Any) -> None:
    """Dopo un potere violento il combattimento inizia solo se i due sono ancora nella stessa stanza (telekinesis, teleport)."""
    world, room, other = fake_world
    pg, _ = psionist(world, room)
    orco = mob(world, room)
    room.characters_present = [pg, orco]
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)

    def shove(critter: Any, direction: str) -> None:
        room.characters_present.remove(critter)
        critter.room = other

    monkeypatch.setattr(psi, "move", shove)
    cast(pg, ("telekinesis", "orco", "north"), mode="mind")
    assert orco.room is other and pg.fighting is None and orco.fighting is None


def test_disintegrate_distrugge_l_equipaggiamento_che_non_resiste(fake_world: Any, monkeypatch: Any) -> None:
    from pachimud.object.enums import ObjectWearPosition as P

    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    orco = mob(world, room)
    orco.equipped[P.BODY] = NS(short_description="una corazza", proto=NS(affects={}), affects={})
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)
    monkeypatch.setattr(psi, "item_save", lambda *a: False)
    monkeypatch.setattr(psi, "unequip", lambda ch, pos: ch.equipped.pop(pos))
    monkeypatch.setattr(psi, "damage", lambda *a: None)
    psi.disintegrate(power("disintegrate"), pg, orco, 40)
    assert not orco.equipped


def test_disintegrate_avvisa_anche_la_vittima_dell_oggetto_perso(fake_world: Any, monkeypatch: Any) -> None:
    """`disintegrate`: l'oggetto distrutto si annuncia `TO_ROOM` a tutti tranne chi lancia, vittima compresa."""
    from pachimud.object.enums import ObjectWearPosition as P

    world, room, _ = fake_world
    pg, _ = psionist(world, room)
    orco = mob(world, room)
    orco.equipped[P.BODY] = NS(short_description="una corazza", proto=NS(affects={}), affects={})
    echoes: list[tuple[str, list[Any]]] = []
    room.echo = lambda key, exclude=(), **_: echoes.append((key, list(exclude)))
    monkeypatch.setattr(psi, "saves_spell", lambda *a: False)
    monkeypatch.setattr(psi, "item_save", lambda *a: False)
    monkeypatch.setattr(psi, "unequip", lambda ch, pos: ch.equipped.pop(pos))
    monkeypatch.setattr(psi, "damage", lambda *a: None)
    psi.disintegrate(power("disintegrate"), pg, orco, 40)
    assert echoes == [("skill:disintegrate.item.room", [pg])]


@pytest.mark.parametrize("flag,expected", [(True, True), (False, False)])
def test_danger_sense_avverte_di_una_trappola_mortale_vicina(flag: bool, expected: bool) -> None:
    from pachimud.zone.room.room import Room

    class Fake(Room):
        pass

    room = Room.__new__(Room)
    near = NS(flags=["DEATH"] if flag else [])
    room.exits = {0: NS(target_room=near)}  # type: ignore[assignment]
    critter = NS(is_affected=lambda n: n == "DANGER_SENSE", t=lambda key, **kw: key)
    assert bool(room._danger(critter)) is expected
