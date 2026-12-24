"""`definitions/commands/*.yaml`: alias e metadati dei comandi a strati (F11.12). Il YAML sovrascrive il decoratore, un'estensione puo'
ridefinire i metadati del nucleo, `validate` segnala i errori con file e riga."""

from pathlib import Path
from fakes import NS
from typing import Any

import pytest

from pachimud.character.enums import Position
from pachimud.command import discover_commands, layers
from pachimud.command.definitions import PACKAGED, CommandsFile, read_entries
from pachimud.command.parser import parse
from pachimud.command.registry import COMMANDS, command, requires_level
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content.validate import validate_content
from pachimud.registries import isolated


def layer(tmp_path: Path, text: str, name: str = "extra") -> Path:
    """Una cartella di contenuti con un solo `commands/<name>.yaml`."""
    folder = tmp_path / name
    (folder / "commands").mkdir(parents=True)
    (folder / "commands" / "mio.yaml").write_text(text, encoding="utf-8")
    return folder


def person(position: Position = Position.STANDING, level: int = 1) -> tuple[Any, list[str]]:
    """Un personaggio finto: livello, posizione, attesa e i messaggi che riceve (la chiave)."""
    said: list[str] = []
    return NS(position=position, wait_until=0.0, levels={"warrior": level}, level=level, t=lambda k, **kw: k, message=said.append), said


def test_the_packaged_layer_is_the_same_folder() -> None:
    """Il percorso di serie di `definitions.py` e' quello della configurazione (qui non si importa la configurazione)."""
    assert PACKAGED == PACKAGED_DEFINITIONS and (PACKAGED / "commands").is_dir()


def test_every_packaged_file_matches_the_schema() -> None:
    """Ogni file di serie e' valido per `CommandsFile` e nomina solo comandi che esistono (o social)."""
    from pachimud.social.loader import load_socials

    discover_commands()
    names = {c.name for c in COMMANDS.values()} | set(load_socials([PACKAGED]))
    for path, name, entry in read_entries([PACKAGED]):
        assert CommandsFile.model_validate({"commands": {name: entry}}), path
        assert name in names, f"{path.name}: {name}"


def test_a_layer_overrides_the_core_metadata_and_adding_it_back_restores_it(tmp_path: Path) -> None:
    """Un'estensione ridefinisce livello, posizione minima, `waits`, descrizione e alias (`+aliases`) di un comando di serie; riapplicando
    solo lo strato di serie tutto torna com'era."""
    extra = layer(tmp_path, "commands:\n  north: {min_position: RESTING, min_level: 5, waits: true, description: Nord!, '+aliases': [settentrione]}\n")
    with isolated():
        discover_commands()
        north = COMMANDS["north"]
        before = (north.min_position, north.min_level, north.waits, north.description, north.aliases)
        layers.apply_command_definitions([PACKAGED, extra])
        assert (north.min_position, north.min_level, north.waits, north.description) == (Position.RESTING, 5, True, "Nord!")
        assert north.aliases[:3] == ("n", "nord", "settentrione") and COMMANDS["settentrione"] is north
        ch, said = person(Position.SITTING)
        north(ch)  # seduto: ora basta riposare, ma il livello 5 manca
        assert said == ["errors.level_required"]
        layers.apply_command_definitions()
        assert (north.min_position, north.min_level, north.waits, north.description, north.aliases) == before
        assert "settentrione" not in COMMANDS


def test_an_entry_outside_the_schema_is_skipped_with_a_warning_and_the_others_apply(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """All'avvio e a ogni `apply_command_definitions` una voce fuori schema (`min_level: [1]`) non si applica e si segnala; le altre voci dello
    stesso file restano. Prima la lista finiva in `min_level` com'era e il comando si rompeva al primo uso."""
    extra = layer(tmp_path, "commands:\n  north: {min_level: [1]}\n  south: {min_level: 7}\n")
    with isolated():
        discover_commands()
        north_level = COMMANDS["north"].min_level
        with caplog.at_level("WARNING", logger="pachimud.command.layers"):
            layers.apply_command_definitions([PACKAGED, extra])
        assert COMMANDS["north"].min_level == north_level and COMMANDS["south"].min_level == 7
        assert any("commands.north" in r.getMessage() and "min_level" in r.getMessage() for r in caplog.records)
        layers.apply_command_definitions()
        assert COMMANDS["south"].min_level != 7


def test_the_yaml_overrides_the_decorator_and_plus_minus_are_relative_to_it(tmp_path: Path) -> None:
    """Il decoratore e' il default: `aliases` lo sostituisce, `+aliases`/`-aliases` lo modificano; `min_level` agisce anche su
    `requires_level` (la sua cella) e un livello chiesto dal YAML vale anche dove il decoratore non ne ha."""
    extra = layer(tmp_path, "commands:\n  zorp: {'-aliases': [zz], '+aliases': [zorpa], min_position: SLEEPING}\n  quux: {min_level: 9}\n  zap: {min_level: 1}\n")
    with isolated():
        @command("zorp", aliases=("zz", "zp"), min_position=Position.STANDING)
        def zorp(ch: Any, *_: str) -> None:
            """Prova."""

        @command("quux")
        @requires_level(30)
        def quux(ch: Any, *_: str) -> None:
            """Prova."""

        @command("zap")
        def zap(ch: Any, *_: str) -> None:
            """Prova."""

        assert zorp.aliases == ("zz", "zp") and zorp.min_position == Position.STANDING
        layers.apply_command_definitions([PACKAGED, extra])
        order = list(COMMANDS)
        at = order.index("zorp")  # gli alias dati dal YAML stanno subito dopo il nome: l'ordine decide le abbreviazioni
        assert order[at:at + 3] == ["zorp", "zp", "zorpa"] and at < order.index("quux")
        assert zorp.aliases == ("zp", "zorpa") and "zz" not in COMMANDS and COMMANDS["zorpa"] is zorp and zorp.min_position == Position.SLEEPING
        assert (quux.min_level, zap.min_level) == (9, 1)
        weak, said = person(level=5)
        quux(weak)  # `requires_level(30)` ora chiede 9
        zap(person(level=0)[0])
        assert said == ["errors.level_required"]
        layers.apply_command_definitions()
        assert (quux.min_level, zap.min_level, zorp.aliases) == (30, 0, ("zz", "zp"))


def test_language_aliases_never_take_an_english_name(tmp_path: Path) -> None:
    """Un alias di lingua che e' il nome di un comando o l'abbreviazione di un comando inglese finisce in `SKIPPED`; un nome libero si registra."""
    extra = layer(tmp_path, "commands:\n  look: {lang_aliases: {fr: [regarde, kill]}}\n  kick: {lang_aliases: {fr: [coupe, qui]}, shortcuts: [ki]}\n")
    with isolated():
        layers.apply_command_definitions([PACKAGED, *CLASSIC_DEFINITIONS, extra])
        assert COMMANDS["regarde"] is COMMANDS["look"] and COMMANDS["coupe"] is COMMANDS["kick"]
        assert ("kill", "look", f"gia' il comando {COMMANDS['kill'].name}") in layers.SKIPPED
        assert COMMANDS["ki"] is COMMANDS["kick"]  # un nome breve vale anche se e' l'abbreviazione di un altro comando
        func, _ = parse("regarde")
        assert func is COMMANDS["look"]
        layers.apply_command_definitions()
        assert "regarde" not in COMMANDS and "ki" not in COMMANDS and "regarde" not in COMMANDS["look"].aliases  # tolti con lo strato


def issues(tmp_path: Path, text: str) -> list[tuple[str, str, str | None, int | None]]:
    """I problemi di `validate` per uno strato di soli comandi (sopra quello di serie)."""
    extra = layer(tmp_path, text)
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, extra], "en", [], None)
    return [(i.level, i.code, Path(i.file).name if i.file else None, i.line) for i in report.issues if i.code.startswith("command-") or i.code in ("schema", "unknown-key")]


def test_validate_reports_each_mistake_with_file_and_line(tmp_path: Path) -> None:
    """Comando sconosciuto, alias doppio, alias con spazi, valori non validi e chiave sconosciuta: ognuno con file e riga."""
    found = issues(tmp_path, "commands:\n  nothere: {aliases: [x1]}\n  look: {aliases: [gaze, 'two words']}\n  kick: {aliases: [gaze]}\n"
                             "  flee: {min_position: UPRIGHT}\n  bash: {min_level: -1}\n  rest: {colour: red}\n")
    codes = {(code, line) for _, code, _, line in found}
    assert ("command-unknown", 2) in codes
    assert ("command-alias-invalid", 3) in codes
    assert ("command-alias-duplicate", 4) in codes
    assert {("schema", 5), ("schema", 6)} <= codes
    assert ("unknown-key", 7) in codes
    assert all(name == "mio.yaml" for _, _, name, _ in found)


def test_validate_flags_a_declared_command_that_already_exists_and_a_missing_group(tmp_path: Path) -> None:
    """Dichiarare con `type` un comando Python e' un errore; senza `group` un comando dichiarato non e' valido."""
    messages = "{on: commands.misc.brief.on, off: commands.misc.brief.off}"
    found = issues(tmp_path, f"commands:\n  look: {{type: toggle, flag: x, messages: {messages}}}\n  fresh: {{type: toggle, flag: x, messages: {messages}}}\n")
    codes = {code for _, code, _, _ in found}
    assert {"command-declared-exists", "command-group-missing"} <= codes


def test_validate_is_clean_on_the_packaged_content() -> None:
    """Il contenuto di serie non ha problemi di comandi (nemmeno avvisi: gli alias italiani non confliggono)."""
    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS], "en", [], None)
    assert [i for i in report.issues if i.code.startswith("command-")] == []


@pytest.mark.parametrize("text, code", [("[]", "command-file-invalid"), ("commands: [a]", "command-file-invalid")])
def test_validate_rejects_a_file_with_the_wrong_shape(tmp_path: Path, text: str, code: str) -> None:
    """Un file che non e' `commands: {nome: {...}}` e' un errore, non un'eccezione."""
    assert code in {c for _, c, _, _ in issues(tmp_path, text)}


@pytest.mark.parametrize("kind", ["toggle", "move", "position", "text"])
def test_new_command_writes_a_template_that_validates(tmp_path: Path, kind: str) -> None:
    """`pachimud new command <nome> --type <tipo>` crea il YAML e i cataloghi (it + en): senza un solo errore ne' avviso di `validate`
    (TODO a parte) e il comando poi funziona; un nome gia' usato si rifiuta."""
    from pachimud.content.scaffold import ScaffoldError, apply_plan, plan_new

    report = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS], "en", [], None)
    root = tmp_path / "mio"
    written = apply_plan(plan_new("command", f"mio{kind}", root, report.index, obj_type=kind))
    assert (root / "commands" / f"mio{kind}.yaml") in written and (root / "locales" / "it" / f"command_mio{kind}.yaml") in written
    after = validate_content([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, root], "en", [], None)
    assert [(i.code, i.message) for i in after.issues if i.level == "error" or i.code.startswith("command-")] == []
    with isolated():
        layers.apply_command_definitions([PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS, root])
        assert COMMANDS[f"mio{kind}"].group == f"mio{kind}"
        layers.apply_command_definitions()
    with pytest.raises(ScaffoldError):
        plan_new("command", "look", root, report.index, obj_type=kind)
    with pytest.raises(ScaffoldError):
        plan_new("command", "xx", root, report.index, obj_type="nope")


def test_group_override_and_declared_commands_keep_their_place(tmp_path: Path) -> None:
    """`group` sposta un comando fra i gruppi di `help` (non cambia la sua chiave di catalogo); `before` mette un comando dichiarato
    subito prima di un altro nel registro (le abbreviazioni scelgono il primo che combacia) e, se il comando sparisce dagli strati, esce."""
    from pachimud.command.registry import GROUPS

    messages = "{'on': commands.misc.brief.on, 'off': commands.misc.brief.off}"
    extra = layer(tmp_path, f"commands:\n  look: {{group: custom, group_description: Mio}}\n  zed: {{type: toggle, flag: zed, group: custom, before: look, messages: {messages}}}\n")
    with isolated():
        layers.apply_command_definitions([PACKAGED, extra])
        order = list(COMMANDS)
        assert COMMANDS["look"].group == "custom" and GROUPS["custom"][0] == "Mio" and COMMANDS["look"] in GROUPS["custom"][1]
        assert order.index("zed") + 1 == order.index("look") and [c.name for c in GROUPS["custom"][1]] == ["zed", "look"]
        assert "look" not in [c.name for c in GROUPS["explore"][1]]
        layers.apply_command_definitions()
        assert "zed" not in COMMANDS and "custom" not in GROUPS and COMMANDS["look"].group == "explore"


def test_registrare_un_comando_non_scrive_righe_info(caplog: pytest.LogCaptureFixture) -> None:
    """`pachimud db`/`validate` importano centinaia di comandi: la riga di ogni registrazione e' DEBUG, non INFO su stderr
    (il server scrive invece una riga INFO col totale all'avvio)."""
    caplog.set_level("DEBUG", logger="pachimud.command.registry")
    with isolated():

        @command("zitto_prova")
        def zitto(character: object) -> None:
            """Solo per il test."""

    records = [r for r in caplog.records if "zitto_prova" in r.getMessage()]
    assert records and all(r.levelname == "DEBUG" for r in records)
