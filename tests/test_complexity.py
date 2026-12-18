"""Tetto alla complessita' ciclomatica di `src/` (radon): nessuna funzione oltre il grado C, salvo le eccezioni elencate qui."""

from pathlib import Path

from radon.complexity import cc_visit
from radon.visitors import Function

SRC = Path(__file__).resolve().parents[1] / "src" / "pachimud"
LIMIT = 20
"""L'ultimo valore del grado C."""

ALLOWED = {
    # gia' guidate da tabelle: il numero lo gonfiano le lambda
    "trigger/functions.py::world_checks": 42,
    "trigger/functions.py::who_checks": 41,
    # da spezzare quando le si tocca, dopo aver scritto i test sui rami scoperti
    "character/equipment.py::restriction": 24,
    "command/explore.py::look_at": 25,
    "command/misc.py::run": 25,
    "command/movement.py::move": 26,
    "command/players.py::_who_lines": 21,
    "command/players.py::where": 24,
    "extras/psionic/commands.py::hypnotize_cmd": 29,
    "extras/psionic/commands.py::psi_summon_cmd": 25,
    "command/wiz_god.py::string_cmd": 22,
    "i18n/cli.py::check": 23,
    "server/pachimud_server.py::PachimudServer._session": 23,
    "server/player.py::Player.start_listening": 30,
    "weather/state.py::Weather._weather_change": 24,
}
"""Le funzioni oltre il tetto, con la loro complessita' di oggi: possono scendere, non salire. La lista si accorcia e basta."""


def _over_limit() -> dict[str, int]:
    """Le funzioni e i metodi di `src/` oltre `LIMIT`: `percorso::nome qualificato` -> complessita'."""
    found: dict[str, int] = {}
    for path in sorted(SRC.rglob("*.py")):
        for block in cc_visit(path.read_text(encoding="utf-8")):
            if isinstance(block, Function) and block.complexity > LIMIT:
                name = f"{block.classname}.{block.name}" if block.classname else block.name
                found[f"{path.relative_to(SRC).as_posix()}::{name}"] = block.complexity
    return found


def test_nessuna_funzione_nuova_oltre_il_tetto_e_nessuna_eccezione_peggiorata_o_superata() -> None:
    found = _over_limit()
    too_complex = {name: cc for name, cc in found.items() if cc > ALLOWED.get(name, LIMIT)}
    assert not too_complex, f"troppo complesse (`uvx radon cc -s -n D src`), vanno spezzate: {too_complex}"
    stale = sorted(ALLOWED.keys() - found.keys())
    assert not stale, f"scese sotto il tetto (o rinominate): toglile da ALLOWED: {stale}"
