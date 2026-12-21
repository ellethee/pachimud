"""Le soglie di presentazione (`definitions/tables/presentation.yaml`): valori di serie, un mondo le cambia, `validate` le controlla."""

from operator import ge, gt, le, lt
from pathlib import Path

from pachimud.command.catalog import category_of
from pachimud.command.registry import COMMANDS
from pachimud.command.skills import how_good
from pachimud.config import tables
from pachimud.config.paths import PACKAGED_DEFINITIONS
from pachimud.config.presentation import presentation
from pachimud.content import validate_content
from pachimud.content.summary import build_summary


def test_i_valori_di_serie() -> None:
    """Le frasi che erano scritte in Python escono dalle stesse soglie."""
    p = presentation.consider
    assert [p.level.pick(d, le) for d in (-11, -10, 0, 1, 30, 31)] == ["trivial", "trivial", "even", "luck1", "mad", "suicide"]
    assert [p.ratio.pick(v, gt) for v in (2, 1.0, 0.7, 0.5, 0.35, 0.2, 0.1, 0)] == ["max", "one_half", "third", "same", "bit_lower", "lower", "lowest", "lowest"]
    assert [p.damage.pick(d, le) for d in (0, 0.5, 1.0, 2.0, 2.5, 35.0, 40)] == ["minimal", "minimal", "low", "low", "noticeable", "extremely_painful", "deadly"]
    assert [p.attacks.pick(a, lt) for a in (0, 1, 2, 8, 9)] == ["few", "two", "some", "many", "enormous"]
    assert [how_good(x) for x in (0, 10, 86)] == ["not_learned", "awful", "superb"]
    assert [presentation.health.look.pick(x, ge) for x in (100, 80, 79, 0, -1)] == ["excellent", "few_scratches", "some_cuts", "severe_wounds", "dying"]
    assert [presentation.health.prompt.pick(x, ge) for x in (100, 19, -5)] == ["excellent", "gashed", "dying"]
    assert [presentation.build.height.pick(x, gt) for x in (251, 250, 171, 156, 141, 140)] == ["extremely_tall", "very_tall", "tall", "average_height", "short", "very_short"]
    assert [presentation.build.weight.pick(x, gt) for x in (3.5, 3.1, 2.5, 2.1, 1.7, 1.6)] == ["fat", "large", "sturdy", "average_build", "thin", "frail"]
    c = presentation.consider
    assert (c.detail_attacks, c.detail_damage, c.detail_hit, c.max_percent, presentation.prompt.immortal_from) == (60, 70, 80, 95, 40)
    assert presentation.prompt.default == "H:%h M:%m V:%v> " and set(presentation.prompt.presets) >= {1, 9, 40, 41}
    assert [a.letter for a in presentation.prompt.affect_letters] == ["F", "S", "I", "T", "D", "A"]


def test_la_categoria_dei_comandi_viene_dalla_tabella() -> None:
    """Un comando sta nella categoria del suo gruppo, salvo l'eccezione scritta per il suo nome."""
    assert category_of("look") == 1 and category_of("cast") == 8 and category_of("gtell") == 2
    assert category_of("get") == presentation.command_categories.groups["actions"]
    assert all(name in COMMANDS for name in presentation.command_categories.commands if name not in {"gwho", "telepathy", "wizlist"})


def test_le_fasce_del_riepilogo() -> None:
    """Le fasce di livello dei mob per `validate --report` vengono dalla tabella; chi le supera va in `>` l'ultima."""

    class Mob:
        """Un mob con il solo livello."""

        def __init__(self, level: int) -> None:
            """Il livello."""
            self.level, self.zone_id = level, "z"

    mobs = {i: (Mob(level), "f", 0, Mob(level)) for i, level in enumerate((1, 10, 11, 70, 71))}
    levels = build_summary({}, mobs, {})["z"]["levels"]
    assert levels == {"1-10": 2, "11-20": 1, "51-70": 1, ">70": 1}


def test_un_mondo_cambia_la_tabella(tmp_path: Path) -> None:
    """Un `tables/presentation.yaml` del mondo sostituisce una scala intera e lascia le altre."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "presentation.yaml").write_text(
        "how_good:\n  steps: [{limit: 50, name: poor}]\n  beyond: good\n")
    before = presentation.how_good.model_copy(deep=True)
    try:
        tables.apply_tables([PACKAGED_DEFINITIONS, tmp_path])
        assert [how_good(x) for x in (50, 51)] == ["poor", "good"]
        assert presentation.consider.level.beyond == "suicide"
    finally:
        tables.apply_tables()
    assert presentation.how_good == before


def test_validate_controlla_le_scale(tmp_path: Path) -> None:
    """Soglie nell'ordine sbagliato, una frase che manca in una lingua, una categoria fuori dai 13 e un prompt numero 0 sono segnalati."""
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "presentation.yaml").write_text(
        "how_good:\n  steps: [{limit: 50, name: poor}, {limit: 10, name: awful}]\n  beyond: sublime\n"
        "command_categories:\n  groups: {explore: 14}\n"
        "prompt:\n  presets: {0: 'x'}\n")
    report = validate_content([PACKAGED_DEFINITIONS, tmp_path])
    errors = [i.message for i in report.issues if i.level == "error"]
    assert any("presentation.how_good" in m and "crescenti" in m for m in errors)
    assert any("command_categories.groups.explore" in m for m in errors) and any("presentation.prompt.presets" in m for m in errors)
    assert any("commands.skills.how_good.sublime" in i.message for i in report.issues)
