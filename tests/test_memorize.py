"""`memorize` e `recall` degli stregoni: tetti, studio a tick, lancio senza mana."""

from fakes import NS
from typing import Any

import pytest

from pachimud.character.ability_tables import load_ability_tables
from pachimud.character.character import Character
from pachimud.command.memorize import memorize_cmd
from pachimud.config.loader import load_yaml
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.skill import casting, memorize
from pachimud.skill.casting import cast
from pachimud.skill.schema.loader_skill import LoaderSkill


def _skill(name: str) -> LoaderSkill:
    return LoaderSkill.model_validate(load_yaml(CLASSIC_DEFINITIONS / "skills" / f"{name}.yaml", dict))


def sorcerer(world: Any, room: Any, levels: dict[str, int] | None = None) -> tuple[Character, list[str]]:
    world.skill_manager = NS(skills={"armor": _skill("armor"), "strength": _skill("strength")}, affect_skill=lambda n: None,
                             find=lambda n: None)
    world.ability_tables = load_ability_tables([PACKAGED_DEFINITIONS, CLASSIC_DEFINITIONS])
    lines: list[str] = []
    player = NS(t=lambda key, **kw: key, send_message=lines.append, tell=lambda *ls: lines.extend(ls), writelines=lambda *ls: lines.extend(ls),
                write=lines.append)
    pg = Character(srv=world, name="Stregone", class_levels=levels or {"sorcerer": 10}, level=10, mana_current=100, mana_max=100,
                   intelligence=15, known_skill_ids=["armor", "strength"], skill_percentages={"armor": 100, "strength": 100},
                   player=player)
    pg.room = room
    return pg, lines


def test_tetti_di_memorizzazione(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, _ = sorcerer(world, room)
    assert memorize.max_per_spell(pg) == 6  # livello 10: 4, +2 da stregone puro, +0 Int
    assert memorize.total_max(pg) == 10 + 25 // 2  # livello 10 + learn[15]/2
    pg.class_levels = {"sorcerer": 10, "thief": 5}
    assert memorize.max_per_spell(pg) == 4 and memorize.total_max(pg) == int(10 / 2 * 0.5) + 12


def test_memorize_dopo_i_tick_si_aggiunge_e_recall_lo_consuma(fake_world: Any, monkeypatch: Any, stock_classes: dict) -> None:
    world, room, _ = fake_world
    world.class_manager = NS(classes=stock_classes)  # la classe col cerchio delle magie (il mago)
    pg, lines = sorcerer(world, room)
    pg.position = casting.Position.SITTING
    world.skill_manager.find = lambda n: world.skill_manager.skills.get(n)
    memorize_cmd(pg, "'armor'")
    assert memorize.learning(pg) == [["armor", 0]]  # armor: mago 5, studio di un tick
    assert memorize.tick_memorize(pg)[0] == "commands.memorize.stop"
    assert memorize.memorized(pg) == {"armor": 1} and not memorize.learning(pg)
    pg.position = casting.Position.STANDING  # `armor` si lancia in piedi
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    cast(pg, ("armor", "Stregone"), mode="recall")
    assert pg.mana_current == 100 and not memorize.is_memorized(pg, "armor")  # senza mana, una copia in meno
    lines.clear()
    cast(pg, ("armor", "Stregone"), mode="recall")
    assert "skills.cast.errors.not_memorized" in lines


def test_lo_stregone_puro_deve_usare_recall_e_chi_non_e_psi_non_usa_mind(fake_world: Any) -> None:
    world, room, _ = fake_world
    pg, lines = sorcerer(world, room)
    cast(pg, ("armor", "Stregone"))
    assert lines[-1] == "skills.cast.errors.use_recall" and pg.mana_current == 100
    cast(pg, ("armor", "Stregone"), mode="mind")
    assert lines[-1] == "skills.cast.errors.not_psi"


@pytest.mark.parametrize("best,key", [({"warrior": 5}, "fight"), ({"thief": 5}, "steal"), ({"mage": 5}, "not_your_way")])
def test_memorize_rimanda_le_altre_classi_al_loro_mestiere(fake_world: Any, best: dict[str, int], key: str) -> None:
    world, room, _ = fake_world
    pg, lines = sorcerer(world, room, best)
    memorize_cmd(pg)
    assert lines[-1] == f"commands.memorize.errors.{key}"


def test_memorize_rifiuta_chi_non_ha_forma_umanoide(fake_world: Any, monkeypatch: Any) -> None:
    """Il controllo sugli umanoidi viene prima di ogni altro controllo (anche per gli immortali)."""
    from pachimud.command import memorize as memorize_cmd_module

    world, room, _ = fake_world
    pg, lines = sorcerer(world, room)
    monkeypatch.setattr(memorize_cmd_module, "is_humanoid", lambda ch: False)
    memorize_cmd(pg, "armor")
    assert lines[-1] == "commands.memorize.errors.not_humanoid" and not memorize.learning(pg)


@pytest.mark.parametrize("position,fighting,kept", [
    ("SITTING", False, True), ("RESTING", False, True),  # seduti o a riposo si continua a studiare
    ("STANDING", False, False), ("SLEEPING", False, False),  # alzarsi e dormire interrompono lo studio
    ("SITTING", True, False),  # il combattimento (anche a terra dopo un bash) interrompe lo studio
])
def test_alzarsi_dormire_o_combattere_interrompe_lo_studio(fake_world: Any, position: str, fighting: bool, kept: bool) -> None:
    """Lo studio si interrompe in piedi, nel sonno, nella fuga e quando si entra in combattimento, e va perso."""
    world, room, _ = fake_world
    pg, _ = sorcerer(world, room)
    memorize.learning(pg).append(["armor", 1])
    pg.position = casting.Position[position]
    pg.fighting = pg if fighting else None
    messages = memorize.tick_memorize(pg)
    assert memorize.learning(pg) == ([["armor", 0]] if kept else []) and not memorize.memorized(pg)
    assert messages == ([] if kept else ["commands.memorize.stop"])


@pytest.mark.parametrize("how", ["stand", "sleep", "flee", "set_fighting"])
def test_studio_e_meditazione_si_interrompono_subito_al_cambio_di_posizione(fake_world: Any, how: str) -> None:
    """Studio e meditazione finiscono con `stand`, `sleep`, `flee` e all'inizio di un combattimento: subito, non al tick dopo
    (alzarsi e risedersi fra due tick non salva lo studio)."""
    from pachimud.character.enums import Position
    from pachimud.command.fight import flee_cmd
    from pachimud.command.registry import COMMANDS
    from pachimud.fight.combat import set_fighting

    world, room, _ = fake_world
    pg, lines = sorcerer(world, room)
    pg.position = Position.SITTING
    memorize.learning(pg).append(["armor", 5])
    pg.affects["MEDITATE"] = 3
    if how == "set_fighting":
        set_fighting(pg, NS(fighting=None))
    elif how == "flee":
        room.exits = {}  # nessuna uscita: la fuga fallisce, ma lo studio e' gia' finito
        flee_cmd(pg)
    else:
        COMMANDS[how](pg)
    assert not memorize.learning(pg) and "MEDITATE" not in pg.affects
    assert "commands.memorize.stop" in lines and "skill:meditate.wear_off" in lines


def test_in_una_stanza_senza_magia_l_incantesimo_si_dissolve_senza_consumarsi(fake_world: Any, monkeypatch: Any) -> None:
    """La stanza senza magia (non per `mind`) si controlla dopo il tiro, prima di `FORGET` e del mana; la copia memorizzata resta."""
    world, room, _ = fake_world
    pg, lines = sorcerer(world, room)
    room.flags = ["no_magic"]
    echoes: list[str] = []
    room.echo = lambda key, **_: echoes.append(key)
    memorize.memorized(pg)["armor"] = 1
    monkeypatch.setattr(casting, "randint", lambda a, b: 1)
    cast(pg, ("armor", "Stregone"), mode="recall")
    assert lines[-1] == "skills.cast.errors.no_magic" and "skills.cast.room_no_magic" in echoes
    assert memorize.is_memorized(pg, "armor") and not pg.is_affected("ARMOR")
