"""Estensione `pachimud.extras.expedition`: lancio, raduno, scalpi, fine (obiettivo, tempo, comando), aggancio dell'obiettivo di profilo; spenta, niente."""

import importlib
from collections.abc import Iterator
from types import SimpleNamespace as NS
from typing import Any, cast

import pytest
from pydantic import ValidationError

from pachimud import registries
from pachimud.character.character import Character
from pachimud.extras import expedition as extension_module
from pachimud.extras.expedition import service as exp
from pachimud.extras.expedition.schema import Expedition, ExpeditionFile


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima e le spedizioni in memoria si svuotano."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.expedition.commands"))
    extension_module.register()
    yield
    registries.restore(snap)
    exp.RUNS.clear()


DEF = {"id": "faglia", "name": "La Faglia", "room": 2, "rooms": [2, 3], "goal": 6, "gather": 120, "duration": 600}


def _pg(world: Any, room: Any, name: str, tag: str, social: int = 10) -> Character:
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k, "send_message": lambda s, m: None, "tell": lambda s, *lines: None})()
    c = Character(srv=world, name=name, hit_points_current=5, hit_points_max=10, player=cast(Any, pl))
    c.room, c.clan_id, c.clan_social = room, tag, social
    world.pcs[name] = NS(character=c)
    return c


@pytest.fixture
def world(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Un clan `aa` (Ada capo, Bo) e un mondo con la spedizione `faglia`; `send_to_room` annota dove vanno, gloria e obiettivi sono registrati."""
    srv, room, other = fake_world
    srv.pcs, srv.zone_manager = {}, NS(rooms=NS(ext={}))
    srv.i18n = NS(t=lambda k, **a: k)
    exp.catalog(srv)["faglia"] = Expedition.model_validate(DEF)
    moves: list[tuple[str, int]] = []
    monkeypatch.setattr(exp, "send_to_room", lambda ch, vnum: moves.append((ch.name, vnum)))
    rewards: list[tuple[str, int]] = []
    monkeypatch.setattr(exp, "_spawn", lambda coro: None)
    monkeypatch.setattr(exp, "_reward", lambda srv, tag, glory, note: rewards.append((tag, glory)))
    added: list[tuple[str, str]] = []
    monkeypatch.setattr(exp.objectives, "add", lambda ch, counter, **kw: added.append((ch.name, counter)))
    pg = {n: _pg(srv, room, n, "aa", s) for n, s in (("Ada", 1), ("Bo", 10))}
    return {"srv": srv, "moves": moves, "rewards": rewards, "added": added, "pg": pg}


def _mob(room_vnum: int = 2) -> Any:
    return NS(is_mob=True, name="mostro", room=NS(vnum=room_vnum))


def _running(w: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> exp.Run:
    """Ada lancia, Bo si unisce, il raduno finisce."""
    assert exp.launch(w["pg"]["Ada"], "faglia") is None and exp.join(w["pg"]["Bo"]) is None
    r = exp.RUNS[0]
    monkeypatch.setattr(exp, "now", lambda: r.until + 1)
    exp.update(w["srv"])
    assert r.stage == "run"
    return r


def test_schema_rifiuta_campi_sconosciuti_e_obiettivo_zero() -> None:
    with pytest.raises(ValidationError):
        Expedition.model_validate({**DEF, "goal": 0})
    with pytest.raises(ValidationError):
        ExpeditionFile.model_validate({"expeditions": [{**DEF, "colore": "rosso"}]})


def test_lancio_vuole_il_cerchio_una_definizione_nota_e_una_sola_per_clan(world: dict[str, Any]) -> None:
    pg = world["pg"]
    assert exp.launch(pg["Bo"], "faglia") == "level"
    assert exp.launch(pg["Ada"], "boh") == "no_expedition"
    assert exp.launch(pg["Ada"], "faglia") is None
    assert exp.launch(pg["Ada"], "faglia") == "busy"
    assert world["moves"] == [("Ada", 2)] and exp.RUNS[0].origin == {"Ada": pg["Ada"].room.vnum}


def test_raduno_senza_partecipanti_annulla_e_dopo_il_raduno_non_ci_si_unisce(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    assert exp.join(pg["Bo"]) == "none"
    exp.launch(pg["Ada"], "faglia")
    exp.RUNS[0].origin.clear()
    late = exp.RUNS[0].until + 1
    monkeypatch.setattr(exp, "now", lambda: late)
    exp.update(world["srv"])
    assert exp.RUNS == []
    r = _running(world, monkeypatch)
    assert r.stage == "run" and exp.join(pg["Bo"]) == "closed"


def test_scalpi_solo_dei_partecipanti_nelle_stanze_della_spedizione(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    r = _running(world, monkeypatch)
    exp.on_kill(pg["Ada"], _mob(3))
    exp.on_kill(pg["Ada"], _mob(9))  # stanza fuori dalla spedizione
    exp.on_kill(pg["Ada"], NS(is_mob=False, room=NS(vnum=2)))  # non e' un mob
    assert r.scalps == {"Ada": 1}
    exp.on_kill(NS(), _mob())
    assert r.total == 1


def test_obiettivo_raggiunto_chiude_chi_da_lo_scalpo_decisivo_e_conta_con_cinque_scalpi(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    r = _running(world, monkeypatch)
    for _ in range(5):
        exp.on_kill(pg["Ada"], _mob())
    assert exp.RUNS == [r] and world["added"] == []
    exp.on_kill(pg["Ada"], _mob())  # sesto: obiettivo 6
    assert exp.RUNS == [] and world["added"] == [("Ada", "expeditions_ended")]
    assert world["rewards"] == [("aa", 6 * 1 + 15)]
    assert ("Ada", 1) in world["moves"] and ("Bo", 1) in world["moves"]  # tornano dov'erano


def test_chiudere_con_meno_di_cinque_scalpi_non_conta(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    _running(world, monkeypatch)
    for _ in range(4):
        exp.on_kill(pg["Ada"], _mob())
    assert exp.end(pg["Bo"]) == "level"
    assert exp.end(pg["Ada"]) is None
    assert world["added"] == [] and world["rewards"] == [("aa", 4)]  # nessun premio di successo, solo gli scalpi


def test_fine_del_tempo_chiude_per_chi_ha_lanciato(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    r = _running(world, monkeypatch)
    for _ in range(5):
        exp.on_kill(pg["Ada"], _mob())
    monkeypatch.setattr(exp, "now", lambda: r.until + 1)
    exp.update(world["srv"])
    assert exp.RUNS == [] and world["added"] == [("Ada", "expeditions_ended")] and world["rewards"] == [("aa", 5)]


def test_stato_e_rientro_al_login(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = world["pg"]
    assert exp.stats_line(pg["Ada"]) is None
    _running(world, monkeypatch)
    line = exp.stats_line(pg["Ada"])
    assert line is not None and line[0] == "status_run" and line[1]["goal"] == 6
    assert line[1]["seconds"] == line[1]["minutes"] * 60 + line[1]["rest"]  # il testo dice "M minuti e R secondi": R e' il resto, non il totale
    exp.RUNS.clear()
    moved: list[int] = []
    monkeypatch.setattr(Character, "room", NS(vnum=2, is_void=False), raising=False)
    monkeypatch.setattr(Character, "move_to_room", lambda self, vnum: moved.append(vnum))
    world["srv"].start_room = 1
    exp.rescue(pg["Ada"])
    assert moved == [1]


def test_spenta_non_ha_il_comando() -> None:
    registries.unregister_module("pachimud.extras.expedition")
    from pachimud.command.registry import COMMANDS

    assert "expedition" not in COMMANDS
