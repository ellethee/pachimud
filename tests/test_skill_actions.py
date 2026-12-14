"""Il vocabolario delle abilita' d'azione in YAML (`action:` delle skill, `skill/actions.py`; F11.12 punto 4): formule con condizioni,
schema dei passi, fatti e il comando `type: skill`. Il comportamento di `kick` e `bash` e' fotografato in `test_command_equivalence.py`."""

from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest
from pydantic import ValidationError

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.skill.expr import evaluate, variables
from pachimud.skill.schema.loader_skill import LoaderSkill, SkillAction


def test_le_formule_hanno_condizioni_e_confronti() -> None:
    assert evaluate("level if monk or barbarian else level // 2", level=20, monk=0, barbarian=0) == 10
    assert evaluate("level if monk or barbarian else level // 2", level=20, monk=0, barbarian=3) == 20
    assert evaluate("(v - 10) * 5 if v > 12 else 0", v=13) == 15 and evaluate("(v - 10) * 5 if v > 12 else 0", v=12) == 0
    assert [evaluate(f, a=3) for f in ("1 < a < 5", "a == 4", "not a", "a and 0", "0 or a")] == [1, 0, 0, 0, 3]
    assert evaluate("x + level", {"x": 2}, level=1) == 3  # i nomi di `scope` si leggono solo se la formula li usa


def test_variables_vede_tutti_i_rami_e_rifiuta_il_resto() -> None:
    assert variables("0 if immortal else dice(level, 2) if monk else pulse") == {"immortal", "level", "monk", "pulse"}
    for bad in ("1 if a.b else 2", "'testo'", "open(1)", "max(a, key=1)", "[a]"):
        with pytest.raises(ValueError):
            variables(bad)


def test_ogni_passo_vuole_il_suo_campo() -> None:
    action = SkillAction.model_validate({"roll": "number(1, 101)", "checks": [{"if": "too_big", "say": "x"}],
                                         "success": [{"type": "damage", "amount": 0}, {"type": "wait", "who": "victim", "pulses": "pulse"}]})
    assert action.checks[0].if_ == "too_big" and action.success[1].who == "victim"
    with pytest.raises(ValidationError, match="vuole 'pulses'"):
        SkillAction.model_validate({"roll": 1, "success": [{"type": "wait"}]})
    with pytest.raises(ValidationError):
        SkillAction.model_validate({"roll": 1, "failure": [{"type": "stun"}]})  # un passo che non c'e'


def _world(skill: LoaderSkill) -> tuple[Any, Character, Any]:
    """Una stanza con chi agisce (un mob senza classi, quindi senza `ability`) e un orco."""
    from pachimud.mob.mob import Mob

    said: list[str] = []
    room = NS(vnum=1, is_void=False, flags=[], characters_present=[], objects_present=[], echo=lambda *a, **k: None)
    srv = NS(room=lambda vnum: room, mobs={}, pcs={}, linkdead={}, skill_manager=NS(skills={skill.skill_id: skill}))
    pl = NS(language="en", t=lambda k, **kw: k, send_message=said.append, tell=lambda *x: said.extend(x))
    ch = Character(srv=srv, name="Alfa", hit_points_current=50, hit_points_max=50, class_levels={"warrior": 10}, player=pl,  # type: ignore[arg-type]
                   skill_percentages={skill.skill_id: 100})
    ch.room = room  # type: ignore[assignment]
    orc = Mob(srv=srv, name="Orco", keywords="orco", is_mob=True, hit_points_current=50, hit_points_max=50, level=5)  # type: ignore[arg-type]
    orc.room = room  # type: ignore[assignment]
    srv.mobs[1] = orc
    return srv, ch, NS(said=said, orc=orc)


def test_un_comando_skill_esegue_l_azione_della_skill(monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.command import declared

    skill = LoaderSkill.model_validate({
        "skill_id": "spinta", "kind": "skill", "name": "spinta", "messages": {"player.push": "push"},
        "action": {"checks": [{"if": "peaceful", "say": "fight.skill.peaceful"}], "roll": 1,
                   "success": [{"type": "message", "key": "push"}, {"type": "position", "who": "victim", "position": "SITTING"},
                               {"type": "wait", "pulses": "pulse * 2", "if": "victim_alive"}]},
    })
    srv, ch, seen = _world(skill)
    run = declared._skill("spinta", {"skill": "spinta"})
    run(ch, seen.orc)
    assert seen.said == ["skill:spinta.player.push"] and seen.orc.position == Position.SITTING and ch.wait_until > 0
    srv.room(1).flags = ["PEACEFUL"]
    run(ch, seen.orc)
    assert seen.said[-1] == "fight.skill.peaceful"
    run(ch, None)  # senza parola e senza combattimento: nessun bersaglio
    assert seen.said[-1] == "fight.skill.no_target"
    srv.skill_manager.skills.clear()  # la skill tolta da uno strato: il comando lo dice e non fa nulla
    run(ch, seen.orc)
    assert seen.said[-1] == "fight.skill.wrong_class"


SPINTONE = """skill_id: spintone
kind: skill
name: spintone
action:
  ability: spintone
  checks:
    - {if: too_bigg, say: fight.skill.no_space}
    - {if: too_big, say: 'skill:spintone.errors.huge'}
    - {if: peaceful, say: fight.skill.nothere}
  roll: "number(1, 101) + victim.level"
  success:
    - {type: message, key: push}
    - {type: damage, amount: 'level if monk else 1'}
messages:
  player.fall: {it: Cadi., en: You fall.}
"""
"""Una skill con un errore per riga: 7 nome sconosciuto, 8 testo che la skill non ha, 9 chiave che i cataloghi non hanno, 10 formula
non ammessa, 12 passo `message` senza testi; `monk` (una classe) va bene."""


def test_validate_controlla_le_azioni_con_file_e_riga(tmp_path: Path) -> None:
    """Formula illeggibile, nome che non e' ne' un fatto ne' una classe, passo sconosciuto, testi mancanti, comando `type: skill` senza azione."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content.validate import validate_content

    extra = tmp_path / "extra"
    (extra / "skills").mkdir(parents=True)
    (extra / "commands").mkdir()
    (extra / "skills" / "spintone.yaml").write_text(SPINTONE, encoding="utf-8")
    (extra / "skills" / "rotto.yaml").write_text("skill_id: rotto\nkind: skill\nname: rotto\naction:\n  roll: 1\n  failure:\n    - {type: stun}\n",
                                                encoding="utf-8")
    (extra / "commands" / "mio.yaml").write_text("commands:\n  spintone: {type: skill, skill: spintone, group: fight}\n"
                                                 "  calcione: {type: skill, skill: rotto, group: fight}\n", encoding="utf-8")
    report = validate_content([PACKAGED_DEFINITIONS, extra], "en", [], None)
    found = {(i.code, Path(i.file).name if i.file else None, i.line) for i in report.issues}
    assert {("action-invalid", "spintone.yaml", 7), ("action-message-missing", "spintone.yaml", 8), ("action-message-missing", "spintone.yaml", 9),
            ("action-invalid", "spintone.yaml", 10), ("action-message-missing", "spintone.yaml", 12), ("schema", "rotto.yaml", 7),
            ("command-skill-missing", "mio.yaml", 3)} <= found
    assert not any(i.code == "ability-unknown" for i in report.issues)  # la capacita' di un'azione e' nota
    assert not any(i.code == "command-skill-missing" and i.line == 2 for i in report.issues)


def test_pachimud_new_command_non_ha_un_modello_per_type_skill(tmp_path: Path) -> None:
    from pachimud.content.scaffold import ScaffoldError, plan_new
    from pachimud.content.validate import Index

    with pytest.raises(ScaffoldError, match="action:"):
        plan_new("command", "spintone", tmp_path, Index(), obj_type="skill")


def test_i_passi_e_i_fatti_di_springleap_e_berserk() -> None:
    """F12.1: `peaceful` prima di tutto, `no_target`, `self_target: null` col fatto `self` fra i controlli, `before`, `mana`, `affect`,
    `update_pos`, i nomi delle posizioni e `affected_<effetto>`."""
    from pachimud.command import declared

    skill = LoaderSkill.model_validate({
        "skill_id": "slancio", "kind": "skill", "name": "slancio", "messages": {"player.go": "go"},
        "action": {"peaceful": True, "no_target": "x.none", "self_target": None, "roll": 1,
                   "checks": [{"if": "position > SITTING", "say": "x.stand"}, {"if": "self", "say": "x.self"},
                              {"if": "affected_rage", "say": "x.again"}],
                   "before": [{"type": "message", "key": "go"}],
                   "success": [{"type": "mana", "amount": 15}, {"type": "affect", "name": "RAGE", "duration": "level"},
                               {"type": "position", "position": "STANDING"}, {"type": "update_pos"}]},
    })
    srv, ch, seen = _world(skill)
    run = declared._skill("slancio", {"skill": "slancio"})
    ch.mana_current = 10
    run(ch, None)
    run(ch, seen.orc)
    ch.position = Position.SITTING
    run(ch, ch)
    assert seen.said == ["x.none", "x.stand", "x.self"]
    run(ch, seen.orc)
    assert seen.said[-1] == "skill:slancio.player.go" and ch.mana_current == 0 and ch.affects["RAGE"] == 10
    assert ch.position == Position.STANDING
    ch.position = Position.SITTING
    run(ch, seen.orc)
    assert seen.said[-1] == "x.again"
    srv.room(1).flags = ["PEACEFUL"]
    run(ch, None)  # la stanza pacifica viene prima del bersaglio
    assert seen.said[-1] == "fight.skill.peaceful"


def test_schema_e_nomi_dei_passi_nuovi(tmp_path: Path) -> None:
    """Un passo `affect` vuole nome e durata; i nomi nuovi delle formule; `validate` controlla il testo di `no_target`."""
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content.validate import validate_content
    from pachimud.skill.actions import is_fact

    with pytest.raises(ValidationError, match="vuole 'duration'"):
        SkillAction.model_validate({"roll": 1, "success": [{"type": "affect", "name": "RAGE"}]})
    assert SkillAction.model_validate({"roll": 1, "success": [{"type": "update_pos", "who": "victim"}]}).success[0].who == "victim"
    assert all(map(is_fact, ("self", "fighting", "position", "SITTING", "affected_berserk"))) and not any(map(is_fact, ("affected_", "sitting")))
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "slancio.yaml").write_text(
        "skill_id: slancio\nkind: skill\nname: slancio\naction:\n  no_target: fight.skill.manca\n  roll: 'number(1, 101) + affected_x'\n",
        encoding="utf-8")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path], "en", [], None)
    found = {(i.code, i.line) for i in report.issues if i.file and Path(i.file).name == "slancio.yaml"}
    assert found == {("action-message-missing", 5)}


@pytest.mark.parametrize("name", ["kick", "bash"])
def test_kick_e_bash_rifiutano_nelle_stanze_pacifiche(name: str) -> None:
    """`kick` e `bash` chiamano `check_peaceful` prima di tutto: nessuna attesa, nessuna
    caduta, nessun apprendimento (`peaceful: true` nel loro YAML)."""
    from pachimud.command import declared
    from pachimud.config.loader import load_yaml
    from pachimud.config.paths import PACKAGED_DEFINITIONS

    skill = LoaderSkill.model_validate(load_yaml(PACKAGED_DEFINITIONS / "skills" / f"{name}.yaml", dict))
    srv, ch, seen = _world(skill)
    srv.room(1).flags = ["PEACEFUL"]
    declared._skill(name, {"skill": name})(ch, seen.orc)
    assert seen.said == ["fight.skill.peaceful"] and ch.wait_until == 0 and ch.position == Position.STANDING
