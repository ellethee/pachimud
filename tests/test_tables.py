"""I cataloghi di `definitions/tables/` a strati (`config/tables.py`): uno strato aggiunge, ridefinisce e toglie voci; `validate` controlla i
file con file e riga; una ricarica e' tutto o niente."""

from pathlib import Path

import pytest

from pachimud.config import tables
from pachimud.config.layers import deep_merge
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.packs.classic import definitions_path as CLASSIC_DEFINITIONS
from pachimud.content import validate_content
from pachimud.content.flags import catalog, lookup


@pytest.fixture
def layer(tmp_path: Path) -> Path:
    """Una cartella di contenuti vuota con `tables/` (a fine test i cataloghi tornano quelli di serie: `conftest._packaged_tables`)."""
    (tmp_path / "tables").mkdir()
    return tmp_path


def _write(root: Path, name: str, text: str) -> Path:
    """Scrive `tables/<name>.yaml` nello strato."""
    path = root / "tables" / f"{name}.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_deep_merge_removes_an_entry_with_minus_and_nothing() -> None:
    assert deep_merge({"a": {"x": 1}, "b": [1, 2]}, {"-a": None, "-b": [1], "+b": [3]}) == {"b": [2, 3]}


def test_a_layer_adds_redefines_and_removes_flags(layer: Path) -> None:
    from pachimud.mob.behavior import _flags
    from pachimud.zone.room.flag_helpers import canonical_flag

    _write(layer, "flags", "room:\n  ECHO: {aliases: [ECO], description: {it: Eco., en: Echo.}}\n  DARK: {'+aliases': [BUIA]}\n  -NO_TRACK: ~\n")
    assert _flags(type("R", (), {"flags": ["eco"]})()) == {"ECO"}  # in cache prima dello strato
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    assert lookup("room", "eco").name == "ECHO" and catalog("room")["ECHO"].origin == "pachimud" and catalog("room")["ECHO"].implemented  # type: ignore[union-attr]
    assert lookup("room", "buia").name == "DARK" and catalog("room")["DARK"].it.startswith("Buia")  # type: ignore[union-attr]
    assert "NO_TRACK" not in catalog("room") and canonical_flag("eco") == "ECHO"
    assert _flags(type("R", (), {"flags": ["eco"]})()) == {"ECHO"}  # la cache dei flag dei mob si svuota col catalogo
    tables.apply_tables()
    assert lookup("room", "eco") is None and "NO_TRACK" in catalog("room") and canonical_flag("eco") == "ECO"


def test_a_broken_layer_changes_nothing(layer: Path) -> None:
    _write(layer, "flags", "room:\n  ECHO: {implemented: forse}\n")
    with pytest.raises(Exception):
        tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    assert "ECHO" not in catalog("room") and tables.current_roots() == [PACKAGED_DEFINITIONS, *CLASSIC_DEFINITIONS]


def test_validate_checks_the_table_files_with_file_and_line(layer: Path) -> None:
    path = _write(layer, "flags", "room:\n  ECHO: {aliases: [DARK], descrption: {it: x}}\n  OTHER: {implemented: forse}\nmob:\n  ONE: {aliases: [UNO]}\n  TWO: {aliases: [UNO]}\n")
    issues = {(i.code, i.line) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path)}
    assert {("unknown-key", 2), ("schema", 3)} <= issues
    _write(layer, "flags", "room:\n  ECHO: {aliases: [DARK], implies: [NIENTE], description: {it: Eco., en: Echo.}}\nmob:\n  ONE: {aliases: [UNO], description: {it: x, en: x}}\n  TWO: {aliases: [UNO]}\n")
    issues = {(i.code, i.line) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path)}
    assert issues == {("flag-alias-duplicate", 2), ("flag-implies-unknown", 2), ("flag-alias-duplicate", 5), ("flag-description-missing", 5)}
    assert "ECHO" not in catalog("room")  # validate prova gli strati e poi torna a quelli di prima


def test_a_layer_adds_an_objective_that_counts_and_completes(layer: Path) -> None:
    from pachimud.objectives import BY_ID, OBJECTIVES
    from pachimud.objectives.catalog import BY_COUNTER

    path = _write(layer, "objectives", "objectives:\n  cantastorie: {counter: songs, target: 3}\n  fanatico: {target: 10}\n  -stilista: ~\n")
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    assert OBJECTIVES[-1].id == "cantastorie" and BY_COUNTER["songs"] == [BY_ID["cantastorie"]] and "stilista" not in BY_ID
    assert BY_ID["fanatico"].target == 10 and BY_ID["fanatico"].counter == "experience" and len(OBJECTIVES) == 49
    issues = [(i.code, i.line) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path)]
    assert issues == [("catalog-missing", 2)] * 4  # nome e descrizione, in it ed en
    tables.apply_tables()
    assert "cantastorie" not in BY_ID and len(OBJECTIVES) == 49


def test_a_layer_adds_a_spec_and_validate_checks_its_references(layer: Path) -> None:
    from pachimud.spec.catalog import BREATH_ALIASES, catalog, status

    path = _write(layer, "specs", "mob:\n  soffio_nero: {breath: acid, description: {it: Soffio., en: Breath.}}\n"
                                  "  negoziante: {'+requires': [postmaster]}\n  -velenoso: ~\n"
                                  "room:\n  pozzo: {requires: ['flag:NIENTE', 'type:BOH'], breath: fire}\n")
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    assert BREATH_ALIASES["soffio_nero"] == "acid" and status("mob", "soffio_nero") == "alias" and catalog("mob")["negoziante"].requires == ("shop", "postmaster")
    assert "velenoso" not in catalog("mob") and status("mob", "velenoso") is None  # e' fatta di soli dati: tolta la voce, la spec non c'e' piu'
    issues = sorted((i.code, i.line) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path))
    assert issues == [("breath-unknown", 6), ("spec-description-missing", 6), ("spec-description-missing", 6), ("spec-requires-unknown", 6),
                      ("spec-requires-unknown", 6)]  # `negoziante` tiene la descrizione di serie


def test_a_layer_adds_a_wear_flag_with_its_slot(layer: Path) -> None:
    """Un'estensione aggiunge un flag di indossabilita' (`TAIL`, con alias) e lo mette su una posizione che c'e' gia' (`BACK`): `wear`
    lo sceglie, `wear <oggetto> coda` lo trova; senza `slots` per un flag nuovo `validate` lo dice."""
    from fakes import NS

    from pachimud.character import equipment as eq
    from pachimud.object.enums import ObjectWearPosition as P

    _write(layer, "flags", "object_wear:\n  TAIL: {aliases: [CODA], description: {it: Sulla coda., en: On the tail.}}\n")
    path = _write(layer, "equipment", "keywords: {tail: TAIL, horn: HORN}\n'+chain': [TAIL]\nslots: {TAIL: [BACK]}\n"
                                      "'-show_order': [FACE]\narmor_factor: {-BACK: ~}\nskill_apply: {SING: canto}\n")
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    item = NS(proto=NS(wear_flags=["coda", "BODY"], object_type="ARMOR"))
    assert eq.choose_flag(item, allow_wield=False) == "TAIL" and eq.SLOTS["TAIL"] == (P.BACK,) and eq.flags(item) == {"TAIL", "BODY"}
    assert P.FACE not in eq.SHOW_ORDER and P.BACK not in eq.ARMOR_FACTOR and eq.KEYWORDS["tail"] == "TAIL"
    issues = sorted((i.code, i.line) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path))
    assert issues == [("equipment-flag-unknown", 1), ("skill-unknown", 6)]
    tables.apply_tables()
    assert "TAIL" not in eq.SLOTS and "tail" not in eq.KEYWORDS and P.FACE in eq.SHOW_ORDER and eq.ARMOR_FACTOR[P.BACK] == 2


def test_a_layer_adds_an_attack_type_and_validate_wants_its_texts(layer: Path) -> None:
    from fakes import NS

    from pachimud.fight import messages

    path = _write(layer, "attacks", "attacks: {14: strum}\n'+locations': [tail]\ndamage_levels: [0, 2, 4, 10, 15, 25, 35, 45, 60]\n")
    tables.apply_tables([PACKAGED_DEFINITIONS, layer])
    assert messages.attack_name(NS(proto=NS(weapon_type=14))) == "strum" and messages.LOCATIONS[-1] == "tail"
    assert messages.level(60) == 8 and messages.level(61) == 9 and messages.attack_name(NS(proto=NS(weapon_type=3))) == "slash"
    issues = {(i.code, i.line, i.message.split()[4]) for i in validate_content([PACKAGED_DEFINITIONS, layer], "en").issues if i.file == str(path)}
    texts = {(1, f"fight.attack.strum.{p}") for p in ("verb3", "verb2", "noun")} | {(2, "fight.hitloc.tail")}
    texts |= {(3, f"fight.dam.9.{who}") for who in ("you", "victim", "room")}
    assert issues == {("catalog-missing", line, key) for line, key in texts}
