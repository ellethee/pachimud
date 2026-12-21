"""`unregister_*` e `isolated()`: le registrazioni di un test o di un'estensione si tolgono senza toccare quelle di serie."""

import pytest

from pathlib import Path
from typing import Any

from pachimud.command.registry import COMMANDS, GROUPS, command, unregister_command
from pachimud.registries import isolated, snapshot, restore, unregister_module
from pachimud.skill.handlers import _HANDLERS, spell_handler, unregister_spell_handler
from pachimud.spec import mob_special, registry as specs


def test_unregister_functions() -> None:
    @spell_handler("provaxx")
    def h(skill, caster, target, level) -> None: ...  # noqa: ANN001

    @mob_special("provaxx")
    def s(mob, event, **ctx) -> bool: return False  # noqa: ANN001

    @command("provaxx", aliases=("pxx",))
    def c(character) -> None: ...  # noqa: ANN001

    assert unregister_spell_handler("provaxx") and not unregister_spell_handler("provaxx")
    assert specs.unregister("mob", "provaxx") and specs.handler("mob", "provaxx") is None
    assert "pxx" in COMMANDS and unregister_command("provaxx")
    assert "provaxx" not in COMMANDS and "pxx" not in COMMANDS and not unregister_command("provaxx")
    assert not any(f.name == "provaxx" for _, fs in GROUPS.values() for f in fs)


def test_isolated_removes_new_entries_and_restores_replaced_ones() -> None:
    with isolated():
        name = next(iter(_HANDLERS))
        builtin = _HANDLERS[name]
        @spell_handler("solo_qui")
        def h(skill, caster, target, level) -> None: ...  # noqa: ANN001

        @command("solo_qui")
        def c(character) -> None: ...  # noqa: ANN001

        assert "solo_qui" in _HANDLERS and "solo_qui" in COMMANDS
        _HANDLERS[name] = h
    assert "solo_qui" not in _HANDLERS and "solo_qui" not in COMMANDS
    assert len(_HANDLERS) > 10 and "look" in COMMANDS  # quelli di serie restano
    assert _HANDLERS[name] is builtin


def test_unregister_module_and_snapshot_restore() -> None:
    snap = snapshot()
    with isolated():
        @command("modxx")
        def c(character) -> None: ...  # noqa: ANN001

        c.__module__ = "extfake.sub"
        COMMANDS["modxx"].__module__ = "extfake.sub"
        assert unregister_module("extfake") == 1 and "modxx" not in COMMANDS
        restore(snap)
    assert "look" in COMMANDS


def test_api_facade_exposes_the_documented_names() -> None:
    import pachimud.api as api

    assert all(callable(getattr(api, n)) or n.isupper() for n in api.__all__)  # le costanti (`ERROR`, `WARNING`) non sono funzioni


def test_api_exports_the_types_and_the_package_is_typed() -> None:
    """Un'estensione annota handler e comandi con i tipi di `pachimud.api`, e i controlli di tipo leggono le annotazioni (PEP 561)."""
    from importlib.resources import files

    import pachimud.api as api
    from pachimud.character.character import Character
    from pachimud.character.creature import Creature

    assert api.Creature is Creature and api.Character is Character and {"Mob", "Object", "Room", "LoaderSkill"} <= set(api.__all__)
    assert files("pachimud").joinpath("py.typed").is_file()


def test_api_heal_clamps_and_reports(monkeypatch: pytest.MonkeyPatch) -> None:
    from fakes import NS as SimpleNamespace

    import pachimud.api as api

    hero = SimpleNamespace(hit_points_current=15, hit_points_max=20, position=8, is_dead=False)
    monkeypatch.setattr(api, "update_pos", lambda c: None)  # niente combattimento qui
    assert api.heal(hero, 10) == 5 and hero.hit_points_current == 20 and api.heal(hero, 3) == 0


def test_tell_warns_once_for_a_missing_message_key(caplog: pytest.LogCaptureFixture) -> None:
    from fakes import NS as SimpleNamespace

    import pachimud.api as api

    api._WARNED.clear()
    skill = SimpleNamespace(skill_id="x_skill", message=lambda key: None)
    who = SimpleNamespace(message=lambda text: None, t=lambda key, **kw: key)
    for _ in range(3):
        api.tell(skill, "manca", who)
    assert [r.getMessage() for r in caplog.records if "manca" in r.getMessage()] == [
        "Skill 'x_skill': l'handler usa il messaggio 'manca' ma 'messages:' non lo ha (skill:x_skill.manca)"
    ]


def test_validate_flags_handler_message_keys_the_yaml_lacks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content.validate import validate_content

    (tmp_path / "ext_msg.py").write_text(
        "from pachimud.api import spell_handler, tell\n\n@spell_handler('con_chiave_mancante')\ndef h(skill, caster, target, level):\n"
        "    tell(skill, 'presente', caster)\n    tell(skill, 'assente', caster)\n")
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "mia.yaml").write_text(
        "skill_id: mia\nkind: spell\nname: mia\nhandler: con_chiave_mancante\nmessages: {name: {it: mia, en: mine}, presente: {it: a, en: a}}\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    with isolated():
        report = validate_content([PACKAGED_DEFINITIONS, tmp_path], "it", ["ext_msg"], None)
    assert [i.message for i in report.issues if i.code == "handler-message-missing"] == [
        "skill 'mia': l'handler 'con_chiave_mancante' usa il messaggio 'assente' che 'messages:' non ha"]


def test_trigger_registry_rejects_builtin_names_and_isolated_cleans_up() -> None:
    from pachimud.trigger import registry as tr

    for bad in ("level", "or"):
        with pytest.raises(ValueError, match="di serie"):
            tr.trigger_condition(bad)
    for bad in ("mpecho", "mpkill", "say"):
        with pytest.raises(ValueError, match="di serie"):
            tr.trigger_action(bad)
    with pytest.raises(ValueError, match="minuscolo"):
        tr.trigger_action("Eco")
    with isolated():
        tr.trigger_condition("provacond")(lambda value, ctx, who: True)
        tr.trigger_action("provaazione")(lambda args, ctx: True)
        assert "provacond" in tr.CONDITIONS and "provaazione" in tr.ACTIONS
    assert "provacond" not in tr.CONDITIONS and "provaazione" not in tr.ACTIONS


def test_validate_knows_python_conditions_and_actions(tmp_path: Path) -> None:
    from pachimud.config.paths import PACKAGED_DEFINITIONS
    from pachimud.content.validate import validate_content
    from pachimud.trigger import registry as tr

    zone = tmp_path / "zones" / "zprova"
    zone.mkdir(parents=True)
    (zone / "zone.yaml").write_text("zone_id: zprova\nvnum: 9900\nname: Prova\nbuilder: T\nbottom_vnum: 990000\ntop_vnum: 990099\nreset_mode: NEVER\n")
    (zone / "mobs.yaml").write_text(
        "mobs:\n  - vnum: 990000\n    keywords: prova\n    short_description: prova\n    long_description: prova\n    detailed_description: prova\n"
        "    level: 1\n    thac0: 20\n    armor_class: 10\n    hp_dice: 1d8+10\n    damage_dice: 1d4+0\n    race_id: human\n    sex: NEUTRAL\n"
        "    triggers:\n      - type: greet\n        actions:\n          - if: {mia_cond: 3, altra_cond: 1}\n            then: [mia_azione $n, azione_ignota]\n")

    def codes() -> list[str]:
        report = validate_content([PACKAGED_DEFINITIONS, tmp_path], "it", None, None)
        return sorted(i.message for i in report.issues if i.code.startswith("trigger-"))

    with isolated():
        before = codes()
        tr.trigger_condition("mia_cond")(lambda value, ctx, who: True)
        tr.trigger_action("mia_azione")(lambda args, ctx: True)
        after = codes()
    assert len(before) == 4 and any("'mia_cond'" in m for m in before) and any("'mia_azione'" in m for m in before)
    assert len(after) == 2 and all("'mia_" not in m for m in after)  # restano `altra_cond` e `azione_ignota`


def test_registry_class_registers_replaces_and_cleans_up_by_module() -> None:
    from pachimud.common.registry import REGISTRIES, Registry

    reg: Registry[str, object] = Registry("prova_registro")
    try:
        def rule() -> None: ...

        fake = type("Fake", (), {"__module__": "extprova.sub"})
        assert REGISTRIES["prova_registro"] is reg and reg.add(rule) is rule and reg.register("x", fake) is fake
        assert list(reg) == [f"{__name__}.{rule.__qualname__}", "x"]
        reg.register("x", rule)  # stessa chiave: sostituisce, al suo posto
        assert list(reg.items())[1] == ("x", rule) and len(reg) == 2
        saved = reg.snapshot()
        reg.register("y", fake)
        assert reg.unregister_module("extprova") == 1 and "y" not in reg and reg.unregister("x") and not reg.unregister("x")
        reg.restore(saved)
        assert list(reg.items())[1] == ("x", rule)
        reg.register("y", fake)
        reg.register("x", fake)
        reg.revert(saved)  # fine di `isolated`: via le voci nuove non di `pachimud`, torna quella sostituita
        assert reg == saved
    finally:
        del REGISTRIES["prova_registro"]


def test_shop_handlers_and_breaths_are_cleaned_up_like_the_other_registries() -> None:
    from pachimud.fight.breath import _BREATHS, breath_weapon
    from pachimud.shop.handlers import _HANDLERS as SHOP_HANDLERS, shop_handler

    def fake(*args: Any) -> Any: return None

    fake.__module__ = "extprova"
    with isolated():
        shop_handler("prova_negozio")(fake)
        breath_weapon("prova_soffio")(fake)
        assert unregister_module("extprova") == 2 and "prova_negozio" not in SHOP_HANDLERS and "prova_soffio" not in _BREATHS
        shop_handler("prova_negozio")(fake)
        breath_weapon("prova_soffio")(fake)
    assert "prova_negozio" not in SHOP_HANDLERS and "prova_soffio" not in _BREATHS and "fire" in _BREATHS


def test_resolve_ref_finds_registered_names_and_module_paths() -> None:
    """`resolve_ref`: un nome registrato, `modulo:funzione`, e `None` per il resto (senza eccezioni)."""
    from pachimud.common.registry import resolve_ref

    assert resolve_ref({"a": 1}, "a") == 1
    assert resolve_ref({}, "os.path:join") is not None
    assert resolve_ref({}, "os.path:nonesiste") is None
    assert resolve_ref({}, "modulo_che_non_c_e:f") is None
    assert resolve_ref({}, "semplice") is None


@pytest.mark.parametrize("come", ["register", "restore"])
def test_a_character_state_that_comes_back_brings_its_table_back(come: str) -> None:
    """Togliere uno stato per personaggio toglie la sua tabella da `Base.metadata`; se la stessa classe rientra (il modulo dei modelli non si
    ricarica: e' in cache) deve rientrare anche la tabella, sia con un reload riuscito (`register`) sia con uno fallito (`restore`)."""
    from pachimud.api import CharacterExt, character_state
    from pachimud.database.base import Base
    from pachimud.hooks import CHARACTER_STATES

    class ProvaState(CharacterExt, Base):
        __tablename__ = "ext_provatorna"

    table = Base.metadata.tables["ext_provatorna"]
    character_state("provatorna", ProvaState)
    saved = CHARACTER_STATES.snapshot()
    try:
        CHARACTER_STATES.remove("provatorna")
        assert "ext_provatorna" not in Base.metadata.tables
        if come == "register":
            character_state("provatorna", ProvaState)
        else:
            CHARACTER_STATES.restore(saved)
        assert Base.metadata.tables.get("ext_provatorna") is table
    finally:
        CHARACTER_STATES.remove("provatorna")
