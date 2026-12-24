"""Il pacchetto di esempio `examples/pacco_esempio` caricato come lo caricherebbe un'installazione vera (`extra_definition_paths` +
`extensions`): classe, razza, incantesimi, spec_proc, trigger YAML e comando funzionano davvero, e `validate --strict` passa."""

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from pachimud.character.character import Character
from pachimud.character.enums import Position
from pachimud.character.creation import class_allowed, class_options
from pachimud.command.registry import COMMANDS
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content.validate import validate_content
from pachimud.skill.casting import cast
from pachimud.registries import isolated
from pachimud.spec import registry as spec_registry
from pachimud.trigger import engine

ROOT = Path(__file__).parent.parent
PACK = ROOT / "examples" / "pacco_esempio"
BARD_ROOM, DOCK_ROOM, GROTTO_ROOM = 77701, 77700, 77703


class Screen:
    """Il giocatore finto: raccoglie i messaggi, tradotti in italiano dal traduttore vero del server."""

    language = "it"

    def __init__(self, srv: Any) -> None:
        self.srv = self.server = srv
        self.lines: list[str] = []

    def send_message(self, text: str) -> None:
        """Riceve un messaggio."""
        self.lines.append(text)

    def tell(self, *lines: str) -> None:
        """Riceve piu' righe."""
        self.lines.extend(lines)

    def t(self, key: str, **kwargs: Any) -> str:
        """Traduce con il codice del vero `Player` (anche i testi `skill:<id>.<chiave>` dei YAML delle skill)."""
        from pachimud.server.player import Player

        return Player.t(self, key, **kwargs)  # type: ignore[arg-type]


@pytest.fixture
def config(tmp_path: Path) -> Path:
    """`pachimud.yaml` di prova: i contenuti del repo e il pacchetto con una riga sola in `extensions` (percorso:modulo): ne' PYTHONPATH
    ne' `extra_definition_paths`, i contenuti li dichiara il pacchetto stesso (`definitions_path`)."""
    cfg = tmp_path / "cfg.yaml"
    cfg.write_text(f"start_room: 400001\ndatabase_url: 'sqlite+aiosqlite:///{tmp_path / 'x.db'}'\ndefinition_path: '{ROOT / 'definitions'}'\n"
                   f"extensions: [pachimud.packs.classic, '{PACK}:pacco_esempio']\n")
    return cfg


@pytest.fixture
def clean_pack(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A fine test si tolgono i moduli del pacchetto, le registrazioni (globali) e il suo percorso da `sys.path`."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    with isolated():
        yield
    for name in [n for n in sys.modules if n == "pacco_esempio" or n.startswith("pacco_esempio.")]:
        del sys.modules[name]


@pytest.fixture
def pack_on_path(monkeypatch: pytest.MonkeyPatch, clean_pack: None) -> None:
    """Il pacchetto importabile da `sys.path` (per i test di `validate` con cartelle esplicite)."""
    monkeypatch.syspath_prepend(str(PACK))


@pytest.fixture
def srv(config: Path, clean_pack: None) -> Any:
    """Un vero `PachimudServer` (gestori di razze, classi, magie, zone) con il pacchetto abilitato, la zona del pacchetto caricata e
    resettata."""
    from pachimud.server.pachimud_server import PachimudServer

    server = PachimudServer(config)
    server.zone_manager.load_zone_by_room(DOCK_ROOM)
    return server


def hero(srv: Any, room: int, race: str = "gnoll", **kw: Any) -> Character:
    """Un personaggio vero nella stanza `room`."""
    pl = Screen(srv)
    ch = Character(srv=srv, name="Cantore", race_id=race, race=srv.race_manager.races[race], hit_points_current=40, hit_points_max=40, mana_current=100, mana_max=100,
                   move_current=10, move_max=100, player=pl, **kw)  # type: ignore[arg-type]
    ch.screen = pl
    ch.class_defs = {c: srv.class_manager.classes[c] for c in ch.class_levels if c in srv.class_manager.classes}  # come `ensure_body`
    srv.zone_manager.rooms[room].enter(ch)
    return ch


def mob_in(srv: Any, vnum: int) -> Any:
    """Il mob di vnum dato come l'hanno messo i reset della zona."""
    return next(m for m in srv.mob_manager.mobs.values() if m.vnum == vnum)


def lines(ch: Character) -> list[str]:
    """Quanto ha ricevuto il giocatore di prova."""
    return ch.screen.lines  # type: ignore[attr-defined]


# --- classe e razza (solo YAML) ---


def test_extension_carries_its_content_and_its_path(config: Path, clean_pack: None) -> None:
    """Con `percorso:modulo` in `extensions` (senza PYTHONPATH ne' `extra_definition_paths`) le cartelle di contenuti del pacchetto
    entrano da sole fra gli strati, dopo quelli di serie e prima di `definition_path`."""
    from pachimud.config.loader import load_pachimud_config

    roots = load_pachimud_config(config).definition_roots
    assert PACK / "definitions" in roots and roots.index(PACK / "definitions") == 1 + len(CLASSIC_DEFINITIONS) and roots[: 1 + len(CLASSIC_DEFINITIONS)] == [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]
    assert str(PACK) in sys.path


def test_validate_from_the_config_alone_passes(config: Path, clean_pack: None) -> None:
    """`validate` da un `pachimud.yaml` col pacchetto in una riga: strati, estensione e contenuti si trovano da soli."""
    from pachimud.content.validate import roots_from_config

    roots, extras = roots_from_config(config)
    report = validate_content(roots, "it", extras["extensions"], None, inert=True)
    assert [(i.code, i.message) for i in report.issues] == []
    assert PACK / "definitions" in roots


def test_the_new_class_extends_a_standard_one(srv: Any) -> None:
    bardo, warrior = srv.class_manager.classes["bardo"], srv.class_manager.classes["warrior"]
    assert (bardo.index, bardo.name, bardo.abbreviation) == (12, "Bardo", "Br")
    assert bardo.exp_per_level == warrior.exp_per_level and bardo.titles == warrior.titles  # ereditati con `extends`
    assert bardo.mana.per_level == 3 and warrior.mana.per_level == 0


def test_the_new_class_rules_are_data(srv: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Le regole di classe in dati (F12.1): il bardo eredita dal guerriero gli attacchi in piu' e `tan`, aggiunge `hide` e `scrolls`,
    posa come un ladro e segue le tracce a distanza doppia; niente nel codice nomina `bardo`."""
    from pachimud.character.classes.abilities import has_ability
    from pachimud.command import poses
    from pachimud.command.track import hunt_distance
    from pachimud.fight.combat import attacks_per_round

    bardo = srv.class_manager.classes["bardo"]
    assert bardo.attacks == srv.class_manager.classes["warrior"].attacks and (bardo.poses, bardo.hunt_multiplier) == ("thief", 2)
    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 20}, level=20, skill_percentages={"hunt": 10})
    assert all(has_ability(ch, a) for a in ("hide", "scrolls", "tan", "bash")) and not has_ability(ch, "thievery")
    assert attacks_per_round(ch) == 2.0 and hunt_distance(ch) == 20  # 1 + 20 * 0.05; 10% x2
    monkeypatch.setattr(poses, "randint", lambda lo, hi: lo)
    poses.pose_cmd(ch)
    assert lines(ch)[-1] == "You perform a small cardtrick."  # la prima posa del ladro (le pose non hanno testi italiani)


def test_the_new_race_limits_levels_per_class(srv: Any) -> None:
    gnoll, human = srv.race_manager.races["gnoll"], srv.race_manager.races["human"]
    assert gnoll.class_max_level["bardo"] == 45 and gnoll.class_max_level["warrior"] == 51
    assert class_allowed(gnoll, "bardo") and not class_allowed(gnoll, "druid")
    assert [c.class_id for combo in class_options(gnoll, srv.class_manager.classes) for c in combo].count("druid") == 0
    # una razza di serie estesa dal pacchetto: la classe e' ammessa e scelta alla creazione, il resto resta com'era
    assert human.class_max_level["bardo"] == 51 and human.class_max_level["mage"] == 51
    assert ["bardo"] in [[c.class_id for c in combo] for combo in class_options(human, srv.class_manager.classes)]


def test_the_race_limit_caps_the_character_level(srv: Any) -> None:
    from pachimud.character.leveling import race_max

    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 10}, level=10)
    assert race_max(ch, "bardo") == 45 and race_max(ch, "druid") == 0


# --- incantesimi ---


def test_yaml_only_spell_runs_with_standard_effects(srv: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.skill.casting.randint", lambda a, b: 1)  # la magia riesce
    monkeypatch.setattr("pachimud.skill.effects.saves_spell", lambda *a: False)
    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 12}, level=12, skill_percentages={"nota_acuta": 100})
    gull = mob_in(srv, 77702)
    before = gull.hit_points_current
    cast(ch, ("nota acuta", "gabbiano"))
    assert gull.hit_points_current < before and gull.is_affected("FAERIE_FIRE")
    assert srv.skill_manager.skills["nota_acuta"].levels["bardo"] == 3


def test_the_yaml_heal_spell_heals_and_restores_move(srv: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.skill.casting.randint", lambda a, b: 1)
    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 12}, level=12, skill_percentages={"canto_di_riposo": 100})
    ch.hit_points_current = 5
    cast(ch, ("canto di riposo",))
    assert ch.hit_points_current > 5 and ch.move_current == 10 + 24


def test_python_handler_spell_drains_mana_and_deals_damage(srv: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pachimud.skill.casting.randint", lambda a, b: 1)
    monkeypatch.setattr("pachimud.skill.effects.saves_spell", lambda *a: False)
    monkeypatch.setattr("pacco_esempio.spells.saves_spell", lambda *a: False)
    assert srv.skill_manager.skills["risonanza"].handler == "risonanza"
    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 12}, level=12, skill_percentages={"risonanza": 100})
    gull = mob_in(srv, 77702)
    gull.mana_current = 100
    hp = gull.hit_points_current
    cast(ch, ("risonanza", "gabbiano"))
    assert gull.mana_current == 100 - 24 and gull.hit_points_current == hp - 24


# --- spec_proc di mob in Python ---


def test_the_mob_spec_welcomes_and_heals_whoever_enters(srv: Any) -> None:
    bard = mob_in(srv, 77700)
    assert bard.spec == "bardo_del_fiordo" and spec_registry.handler("mob", "bardo_del_fiordo") is not None
    ch = hero(srv, DOCK_ROOM)
    ch.hit_points_current = 20
    srv.zone_manager.rooms[BARD_ROOM].enter(ch)  # entra dove c'e' il bardo
    from pachimud.spec import registry

    assert registry.room_event(ch.room, "enter", who=ch) is True
    assert ch.hit_points_current == 30 and any("chiude le tue ferite" in m for m in lines(ch))


# --- trigger YAML ---


def test_the_yaml_trigger_answers_according_to_class(srv: Any) -> None:
    sailor = mob_in(srv, 77701)
    assert [t.type for t in sailor.triggers] == ["speech", "greet"]
    outsider = hero(srv, DOCK_ROOM, class_levels={"warrior": 5}, level=5)
    engine.new_pulse()
    engine.say(sailor.room, outsider, "parlami del fiordo")
    assert any("Se solo sapessi cantare" in m for m in lines(outsider))
    assert not any("Tu sei un bardo" in m for m in lines(outsider))


def test_the_yaml_trigger_recognises_the_new_class(srv: Any) -> None:
    sailor = mob_in(srv, 77701)
    bard = hero(srv, DOCK_ROOM, class_levels={"bardo": 5}, level=5)
    engine.new_pulse()
    engine.say(sailor.room, bard, "che fiordo")
    assert any("Tu sei un bardo" in m for m in lines(bard))


def test_the_python_trigger_condition_and_action(srv: Any) -> None:
    """`bardo_esperto` (condizione) ed `eco` (azione) sono scritte in Python in `pacco_esempio/triggers.py`."""
    sailor = mob_in(srv, 77701)
    novice, veteran = hero(srv, DOCK_ROOM, class_levels={"bardo": 2}, level=2), hero(srv, DOCK_ROOM, class_levels={"bardo": 7}, level=7)
    engine.new_pulse()
    engine.say(sailor.room, novice, "il fiordo")
    engine.new_pulse()
    engine.say(sailor.room, veteran, "il fiordo")
    assert any("Tu sei un bardo" in m for m in lines(novice)) and not any("L'eco del fiordo ripete" in m for m in lines(novice))
    assert any("L'eco del fiordo ripete: Cantore canta come un veterano." in m for m in lines(veteran))


# --- comando ---


def test_the_extension_registers_a_command(srv: Any) -> None:
    from pachimud.command.registry import execute_command

    assert "fischia" in COMMANDS
    ch = hero(srv, DOCK_ROOM)
    execute_command(ch, "fischia")
    assert "Fischietti un allegro motivetto." in lines(ch)
    assert ch.ext["pacco_esempio"].whistles == 1  # lo stato per personaggio dell'estensione (`ext_pacco_esempio`)


def test_the_pack_declares_commands_in_yaml_without_python(srv: Any) -> None:
    """`definitions/commands/pacco.yaml`: un `toggle` e un `text` senza una riga di Python, con alias di lingua, posizione minima e messaggi
    nei cataloghi del pacchetto (it + en); gli stessi campi su un comando di serie ne cambiano i metadati."""
    from pachimud.command.registry import execute_command

    assert COMMANDS["nocanti"].group == "pacco" and COMMANDS["silenzio"] is COMMANDS["nocanti"]  # alias di lingua
    assert COMMANDS["nocanti"].min_position == Position.DEAD and COMMANDS["fiordo"].min_position == Position.SLEEPING
    ch = hero(srv, DOCK_ROOM)
    execute_command(ch, "nocanti")
    assert "nocanti" in ch.preferences and lines(ch)[-1] == "D'ora in poi non ascolterai più i canti dei bardi."
    execute_command(ch, "silenzio")
    assert "nocanti" not in ch.preferences and lines(ch)[-1] == "Ora puoi ascoltare di nuovo i canti dei bardi."
    execute_command(ch, "fiordo")
    assert lines(ch)[-1].startswith("Il fiordo dell'Eco\n\nUn braccio di mare stretto") and "per nome." in lines(ch)[-1]
    ch.position = Position.SLEEPING
    execute_command(ch, "nocanti")  # `min_position: DEAD`: si puo' anche da addormentati
    assert "nocanti" in ch.preferences
    ch.position = Position.DEAD
    before = len(lines(ch))
    execute_command(ch, "fiordo")  # `min_position: SLEEPING`: da morti no
    assert len(lines(ch)) == before + 1 and "fiordo" not in lines(ch)[-1]


def test_a_yaml_combat_skill_of_the_pack_is_a_command(srv: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """`skills/spinta.yaml` (`action:`) e `commands/pacco.yaml` (`type: skill`): un'abilita' d'azione senza Python. Il bardo spinge a terra il
    gabbiano (testi del YAML della skill), sbagliando inciampa e impara; un guerriero no (la capacita' e' solo del bardo); in una stanza
    pacifica nessuno."""
    from pachimud.command.registry import execute_command
    from pachimud.skill import expr

    spinta = COMMANDS["spinta"]
    assert (spinta.group, spinta.min_position, spinta.waits) == ("pacco", Position.FIGHTING, True)
    monkeypatch.setitem(expr._FUNCTIONS, "number", lambda a, b: a)  # il tiro piu' basso: riesce
    bard = hero(srv, GROTTO_ROOM, class_levels={"bardo": 10}, level=10, skill_percentages={"spinta": 80})
    gull = mob_in(srv, 77702)
    execute_command(bard, "spinta", "gabbiano")
    assert f"Spingi {gull.name} a terra!" in lines(bard) and gull.position == Position.SITTING and bard.fighting is gull
    monkeypatch.setitem(expr._FUNCTIONS, "number", lambda a, b: b)  # il piu' alto: fallisce
    monkeypatch.setattr("pachimud.fight.combat.randint", lambda a, b: b)  # e si impara dall'errore
    bard.wait_until = 0
    execute_command(bard, "spinta")  # senza parola: chi combatte con il bardo
    assert lines(bard)[-2:] == ["Inciampi a vuoto.", "Impari dai tuoi errori."] and bard.skill_percentages["spinta"] == 81
    warrior = hero(srv, GROTTO_ROOM, class_levels={"warrior": 10}, level=10, skill_percentages={"spinta": 100})
    execute_command(warrior, "spinta", "gabbiano")
    assert lines(warrior)[-1] == "Non sai come si fa."
    srv.zone_manager.rooms[GROTTO_ROOM].flags.append("PEACEFUL")
    bard.wait_until = 0
    execute_command(bard, "spinta")
    assert lines(bard)[-1] == "C'è troppa pace qui per essere violenti."


def test_a_pack_layer_overrides_the_metadata_of_a_core_command(tmp_path: Path, srv: Any) -> None:
    """Un file `commands/*.yaml` di un'estensione ridefinisce alias e posizione minima di un comando di serie; senza lo strato tutto torna."""
    from pachimud.command import layers

    extra = tmp_path / "extra"
    (extra / "commands").mkdir(parents=True)
    (extra / "commands" / "x.yaml").write_text("commands:\n  rest: {'+aliases': [pausa], min_position: SITTING}\n")
    before = (COMMANDS["rest"].aliases, COMMANDS["rest"].min_position)
    layers.apply_command_definitions([*srv.cfg.definition_roots, extra])
    assert COMMANDS["pausa"] is COMMANDS["rest"] and COMMANDS["rest"].min_position == Position.SITTING
    layers.apply_command_definitions(srv.cfg.definition_roots)
    assert (COMMANDS["rest"].aliases, COMMANDS["rest"].min_position) == before and "pausa" not in COMMANDS


def test_the_per_character_state_is_saved_and_loaded(srv: Any, config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Lo stato dichiarato con `character_state` va nella tabella propria `ext_pacco_esempio`: si salva solo se cambia e si ricarica."""
    import asyncio

    from pachimud.character.ext_state import ExtStates
    from pachimud.command.registry import execute_command
    from pachimud.database import migrate

    url = f"sqlite+aiosqlite:///{config.parent / 'x.db'}"
    import importlib

    importlib.import_module("pacco_esempio.models")  # la tabella su `Base.metadata`, come fa `db init` caricando le estensioni

    migrate.init(url)
    from testdb import insert_row, run_on_db

    def seed(conn: Any) -> None:
        insert_row(conn, "account", id=1, username="u")
        insert_row(conn, "player_character", id=10, account_id=1, name="Cantore")

    run_on_db(url, seed)
    monkeypatch.setattr("pachimud.character.ext_state.get_server", lambda: srv)
    ch = hero(srv, DOCK_ROOM)
    assert asyncio.run(ch.ext.save(10)) == 0  # ancora ai default: nessuna riga
    execute_command(ch, "fischia")
    execute_command(ch, "fischia")
    assert asyncio.run(ch.ext.save(10)) == 1 and asyncio.run(ch.ext.save(10)) == 0
    loaded = ExtStates()
    asyncio.run(loaded.load(10))
    assert loaded["pacco_esempio"].whistles == 2


# --- cataloghi di tables/ ---


def test_the_pack_adds_an_attack_type_with_its_texts(srv: Any) -> None:
    """`definitions/tables/attacks.yaml` del pacchetto aggiunge il tipo d'attacco 14 (`strum`) al catalogo di serie: un'arma con
    `weapon_type: 14` lo usa e i messaggi di colpo prendono i verbi dai cataloghi del pacchetto (it + en)."""
    from fakes import NS

    from pachimud.fight import messages

    assert messages.ATTACKS[14] == "strum" and messages.ATTACKS[3] == "slash"  # i tipi di serie restano
    lute = NS(proto=NS(weapon_type=14))
    assert messages.attack_name(lute) == "strum"
    bard, target = hero(srv, DOCK_ROOM), hero(srv, DOCK_ROOM)
    messages.send(bard, target, 3, messages.attack_name(lute))  # 3 danni: "appena"
    assert lines(bard)[-1].startswith("Pizzichi appena ") and " ti pizzica appena " in lines(target)[-1]
    assert srv.i18n.t("fight.attack.strum.verb3", "en") == "strums"


# --- validate ---


def test_validate_strict_passes_with_the_pack(pack_on_path: None) -> None:
    roots = [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, ROOT / "definitions", PACK / "definitions"]
    report = validate_content(roots, "it", ["pacco_esempio"], None, inert=True)
    assert [(i.code, i.message) for i in report.issues] == []


def test_validate_rejects_malformed_effects(tmp_path: Path, pack_on_path: None) -> None:
    """Un refuso nelle chiavi di un effetto (`amout`) o una formula che non si legge sono errori di `validate`, non un `KeyError` al lancio."""
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "rotta.yaml").write_text(
        "skill_id: rotta\nkind: spell\nname: rotta\nmessages: {name: {it: rotta, en: broken}}\neffects:\n"
        "  - {type: damage, amout: '1d4'}\n  - {type: affect, name: SLOW, duration: abc}\n  - {type: restore, stat: hp, amount: 3}\n")
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, ROOT / "definitions", PACK / "definitions", tmp_path], "it", ["pacco_esempio"], None)
    assert [i.code for i in report.issues if i.code == "effect-invalid"] == ["effect-invalid"] * 3


# --- capacita' della classe nuova (nessun id di classe fisso nel codice) ---


def test_the_new_class_has_declared_abilities(srv: Any) -> None:
    """`extends: warrior` eredita le capacita' e `+abilities` ne aggiunge una: il bardo usa gli stessi comandi del guerriero."""
    from pachimud.character.classes.abilities import has_ability

    bardo = srv.class_manager.classes["bardo"]
    assert set(bardo.abilities) == {*srv.class_manager.classes["warrior"].abilities, "memorize", "spinta", "hide", "scrolls"}
    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 10}, level=10)
    assert all(has_ability(ch, a) for a in ("bash", "kick", "rescue", "disarm", "memorize", "panic_flee"))
    assert not has_ability(ch, "backstab") and not has_ability(ch, "layhands")


def test_memorize_is_refused_to_the_warrior_but_not_to_the_bard(srv: Any) -> None:
    from pachimud.command.registry import execute_command

    bard = hero(srv, GROTTO_ROOM, class_levels={"bardo": 10}, level=10)
    bard.position = Position.STANDING
    execute_command(bard, "memorize")
    assert any("LIBRO" in m.upper() or "libro" in m for m in lines(bard))  # mostra il libro
    warrior = hero(srv, GROTTO_ROOM, class_levels={"warrior": 10}, level=10)
    warrior.position = Position.STANDING
    execute_command(warrior, "memorize")
    assert lines(warrior)[-1] == "Credo che sia meglio che tu combatta..." and lines(bard)[-1] != lines(warrior)[-1]  # rimandato al suo mestiere


def test_cast_level_follows_cast_order_of_any_class(srv: Any) -> None:
    from pachimud.skill.casting import cast_level

    ch = hero(srv, GROTTO_ROOM, class_levels={"bardo": 8, "mage": 5}, level=8)
    assert cast_level(ch) == 5  # il mago (cast_order 0) viene prima del bardo
    assert cast_level(hero(srv, GROTTO_ROOM, class_levels={"bardo": 8}, level=8)) == 8


def test_anti_flag_exists_for_the_new_class(srv: Any) -> None:
    from pachimud.character.equipment import restriction
    from pachimud.object.object import Object
    from pachimud.object.schema.loader_object import ArmorProto

    helm = Object(ArmorProto(vnum=1, object_type="ARMOR", wear_flags=["TAKE", "HEAD"], armor_class=3, keywords="x", short_description="x", long_description="x"))
    helm.state["extra_flags"] = ["ANTI_BARDO"]
    assert restriction(hero(srv, GROTTO_ROOM, class_levels={"bardo": 5}, level=5), helm) == "restricted"
    assert restriction(hero(srv, GROTTO_ROOM, class_levels={"warrior": 5}, level=5), helm) is None
