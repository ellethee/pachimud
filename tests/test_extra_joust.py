"""Estensione `pachimud.extras.joust`: sfida, risposta, squadre, eliminazione, punti, fine, divieti e `validate`; spenta, niente."""

import importlib
from collections.abc import Iterator
from fakes import NS
from pathlib import Path
from typing import Any, cast

import pytest
from pydantic import ValidationError

from pachimud import registries
from pachimud.character.character import Character
from pachimud.config.loader import load_yaml
from pachimud.extras import joust as extension_module
from pachimud.packs.classic import definitions_path as CLASSIC
from pachimud.extras.joust import service as joust
from pachimud.extras.joust.schema import Arena, JoustFile
from pachimud.skill import effects
from pachimud.skill.schema.loader_skill import LoaderSkill

SKILLS = CLASSIC / "skills"


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima e le giostre in memoria si svuotano."""
    snap = registries.snapshot()
    importlib.reload(importlib.import_module("pachimud.extras.joust.commands"))
    extension_module.register()
    yield
    registries.restore(snap)
    joust.JOUSTS.clear()


ARENA = {"id": "foro", "name": "Il Foro", "room_a": 1, "room_b": 2, "max_size": 3, "offer": 60, "prepare": 30, "duration": 600}


def _pg(world: Any, room: Any, name: str, tag: str, social: int = 10) -> tuple[Character, list[str]]:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k + "".join(f" {v}" for v in a.values()), "send_message": said.append,
                         "tell": lambda s, *lines: said.extend(lines)})()
    c = Character(srv=world, name=name, hit_points_current=5, hit_points_max=10, player=cast(Any, pl))
    c.room, c.clan_id, c.clan_social = room, tag, social
    world.pcs[name] = NS(character=c)
    return c, said


@pytest.fixture
def clans(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Un mondo con un'arena e due clan: `aa` (Ada capo, Bo) e `bb` (Cy capo, Di); `send_to_room` annota dove vanno."""
    world, room, other = fake_world
    world.pcs, world.zone_manager = {}, NS(rooms=NS(ext={}))
    world.i18n = NS(t=lambda k, **a: k + "".join(f" {v}" for v in a.values()))
    joust.arenas(world)["foro"] = Arena.model_validate(ARENA)
    moves: list[tuple[str, int]] = []
    monkeypatch.setattr(joust, "send_to_room", lambda ch, vnum: (moves.append((ch.name, vnum)), setattr(ch, "room", {1: room, 2: other}[vnum]))[0])
    rewards: list[tuple[str, int]] = []
    monkeypatch.setattr(joust, "_spawn", lambda coro: None)
    monkeypatch.setattr(joust, "_reward", lambda srv, tag, delta, note: rewards.append((tag, delta)))
    people = {n: _pg(world, room, n, t, s) for n, t, s in (("Ada", "aa", 1), ("Bo", "aa", 10), ("Cy", "bb", 2), ("Di", "bb", 10))}
    return {"world": world, "moves": moves, "rewards": rewards, "pg": {n: v[0] for n, v in people.items()}, "said": {n: v[1] for n, v in people.items()}}


def _started(c: dict[str, Any], size: int = 2) -> Any:
    ada, cy = c["pg"]["Ada"], c["pg"]["Cy"]
    assert joust.propose(ada, size, "bb") is None
    assert joust.answer(cy, True) is None
    return joust.JOUSTS[0]


def test_pacchetto_gmcp_clan_joust(clans: dict[str, Any]) -> None:
    pg = clans["pg"]
    assert joust.gmcp_info(NS(character=pg["Ada"]))["fase"] == "nessuna"
    _started(clans)
    data = joust.gmcp_info(NS(character=pg["Ada"]))
    assert (data["fase"], data["arena"], data["clan"], data["avversario"], data["in_piedi"], data["in_piedi_avversario"], data["in_corso"]) == (
        "preparazione", "Il Foro", "AA", "BB", 2, 2, 0)


def test_schema_rifiuta_campi_sconosciuti_e_dimensione_zero() -> None:
    with pytest.raises(ValidationError):
        Arena.model_validate({**ARENA, "max_size": 0})
    with pytest.raises(ValidationError):
        JoustFile.model_validate({"arenas": [{**ARENA, "colore": "rosso"}]})


def test_la_sfida_vuole_il_cerchio_di_comando_un_altro_clan_e_dimensione_valida(clans: dict[str, Any]) -> None:
    pg = clans["pg"]
    assert joust.propose(pg["Bo"], 2, "bb") == "level"
    assert joust.propose(pg["Ada"], 2, "aa") == "self"
    assert joust.propose(pg["Ada"], 9, "bb") == "size"
    pg["Cy"].clan_social = 10
    assert joust.propose(pg["Ada"], 2, "bb") == "no_leader"


def test_rifiuto_e_scadenza_tolgono_la_sfida(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = clans["pg"]
    assert joust.propose(pg["Ada"], 2, "bb") is None
    assert joust.propose(pg["Ada"], 2, "bb") == "busy"
    assert joust.answer(pg["Bo"], True) == "no_offer"
    assert joust.answer(pg["Cy"], False) is None and joust.JOUSTS == []
    assert joust.propose(pg["Ada"], 2, "bb") is None
    t = joust.now()
    monkeypatch.setattr(joust, "now", lambda: t + 61)
    joust.update(clans["world"])
    assert joust.JOUSTS == []


def test_accettazione_porta_le_squadre_in_arena_e_sceglie_il_minimo(clans: dict[str, Any]) -> None:
    j = _started(clans, size=3)
    assert j.size == 2 and j.stage == "prepare"
    assert sorted(clans["moves"]) == [("Ada", 1), ("Bo", 1), ("Cy", 2), ("Di", 2)]
    assert j.origin == {n: 1 for n in ("Ada", "Bo", "Cy", "Di")}


def test_in_preparazione_niente_pkill_poi_si_combatte(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = clans["pg"]
    j = _started(clans)
    assert not joust.allows_pvp(pg["Ada"], pg["Cy"])
    monkeypatch.setattr(joust, "now", lambda: j.until + 1)
    joust.update(clans["world"])
    assert j.stage == "fight"
    assert joust.allows_pvp(pg["Ada"], pg["Cy"]) and not joust.allows_pvp(pg["Ada"], pg["Bo"])


def test_morte_in_giostra_e_eliminazione_con_punto_e_senza_perdite(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = clans["pg"]
    j = _started(clans)
    j.stage = "fight"
    added: list[tuple[str, str]] = []
    monkeypatch.setattr(joust.objectives, "add", lambda ch, counter, **kw: added.append((ch.name, counter)))
    assert joust.saver(pg["Cy"], pg["Ada"]) is True
    assert j.score == {"aa": 1, "bb": 0} and j.fallen == {"Cy"} and added == [("Ada", "joust_points")]
    assert pg["Cy"].hit_points_current == pg["Cy"].hit_points_max
    assert not joust.allows_pvp(pg["Ada"], pg["Cy"])
    assert joust.saver(pg["Ada"], None) is True and j.score["bb"] == 0  # morte senza avversario: eliminato, nessun punto
    assert joust.saver(NS(), pg["Ada"]) is False and joust.saver(pg["Bo"], pg["Di"]) is True  # fuori dalla giostra no; dentro si


def test_squadra_eliminata_chiude_la_giostra_e_da_gloria_e_diario(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg = clans["pg"]
    j = _started(clans)
    j.stage = "fight"
    monkeypatch.setattr(joust.objectives, "add", lambda *a, **k: None)
    joust.saver(pg["Cy"], pg["Ada"])
    joust.saver(pg["Di"], pg["Bo"])
    assert joust.JOUSTS == [] and joust.playing(pg["Ada"]) is None
    assert sorted(clans["moves"][-2:]) == [("Ada", 1), ("Bo", 1)]  # i vincitori tornano dov'erano


def test_fine_del_tempo_vince_chi_ha_piu_punti_e_il_pareggio_non_cambia_nulla(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    pg, got = clans["pg"], []
    monkeypatch.setattr(joust, "_reward", lambda srv, tag, delta, note: got.append((tag, delta, note)))
    monkeypatch.setattr(joust, "_spawn", lambda coro: None)
    j = _started(clans)
    j.score = {"aa": 2, "bb": 1}
    joust.finish(clans["world"], j)
    assert [(t, d) for t, d, _ in got] == [("aa", 10), ("bb", -5)] and "won" in got[0][2] and "lost" in got[1][2]
    got.clear()
    j2 = _started(clans)
    joust.finish(clans["world"], j2)
    assert [(t, d) for t, d, _ in got] == [("aa", 0), ("bb", 0)] and "draw" in got[0][2]


def test_uscita_e_fughe_sono_bloccate_solo_a_chi_gioca(clans: dict[str, Any]) -> None:
    pg = clans["pg"]
    assert joust.no_quit(pg["Ada"]) is None
    _started(clans)
    assert joust.no_quit(pg["Ada"]) == "commands.joust.no_quit"
    assert all(joust.intercept(pg["Ada"], NS(name=name), []) for name in ("flee", "portal", "doorway"))
    assert joust.intercept(pg["Ada"], NS(name="look"), []) is False


PSIONIC = Path(extension_module.__file__).resolve().parents[1] / "psionic" / "definitions"
"""La magia di fuga dei poteri mentali sta nell'estensione `psionic`."""
ESCAPES = ("teleport", "psi_teleport", "word_of_recall", "portal", "succor", "astral_walk", "summon")


@pytest.mark.parametrize("spell_id", ESCAPES)
def test_le_magie_di_fuga_non_partono_in_giostra(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch, spell_id: str) -> None:
    """`run_effects` e' la strada comune di `cast`, pergamene, pozioni e bacchette: la regola vale li'."""
    pg, ran = clans["pg"], []
    monkeypatch.setattr(effects, "run_handler", lambda skill, caster, target, level: ran.append(skill.skill_id))
    spell = load_yaml(PSIONIC / "skills" / f"{spell_id}.yaml" if spell_id == "psi_teleport" else SKILLS / f"{spell_id}.yaml", LoaderSkill).model_copy(update={"effects": []})
    assert spell.escape
    effects.run_effects(spell, pg["Ada"], pg["Ada"], 20)
    assert ran == [spell_id]  # senza giostra parte
    _started(clans)
    effects.run_effects(spell, pg["Ada"], pg["Ada"], 20)
    assert ran == [spell_id] and clans["said"]["Ada"][-1].startswith("commands.joust.no_escape")


def test_chi_e_in_giostra_non_si_porta_via_nemmeno_da_fuori(clans: dict[str, Any]) -> None:
    pg = clans["pg"]
    summon, bless = NS(escape=True), NS(escape=False)
    outsider = NS()
    _started(clans)
    assert joust.no_escape(summon, outsider, pg["Ada"]) == "commands.joust.no_escape"
    assert joust.no_escape(summon, outsider, outsider) is None and joust.no_escape(bless, pg["Ada"], pg["Ada"]) is None


def test_chi_rientra_in_arena_senza_giostra_torna_alla_stanza_iniziale(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    ada, moved = clans["pg"]["Ada"], []
    monkeypatch.setattr(Character, "move_to_room", lambda self, vnum, direction=None: moved.append(vnum))
    joust.rescue(ada)  # ada e' nella stanza 1, che e' una partenza dell'arena
    assert moved == [2]


def test_senza_estensione_non_c_e_il_comando() -> None:
    from pachimud.command.registry import COMMANDS

    assert "joust" in COMMANDS
    registries.unregister_module("pachimud.extras.joust")
    assert "joust" not in COMMANDS


def test_il_nucleo_chiede_alle_regole_death_save_prima_di_far_morire(clans: dict[str, Any]) -> None:
    from pachimud.fight.nodeath import saved_by_room

    ada, cy = clans["pg"]["Ada"], clans["pg"]["Cy"]
    assert saved_by_room(ada, cy) is False  # nessuna giostra
    j = _started(clans)
    j.stage = "fight"
    assert saved_by_room(cy, ada) is True and "Cy" in j.fallen


def test_le_fasi_del_pacchetto_gmcp_vengono_dalla_tabella(clans: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    """`Clan.Joust.fase` legge le parole da `tables/joust.yaml` (`gmcp_stages`)."""
    balance = joust.balance  # quella del servizio: altri test ricaricano i moduli dell'estensione
    assert set(balance.gmcp_stages) == {"none", "offer", "prepare", "fight"}
    monkeypatch.setitem(balance.gmcp_stages, "none", "none")
    assert joust.gmcp_info(NS(character=clans["pg"]["Ada"]))["fase"] == "none"
