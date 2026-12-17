"""Estensione `pachimud.extras.favor`: scelta della divinita', favore, offerte, doni, uccisioni, decadimento, trigger e `validate`; spenta, niente."""

import importlib
from collections.abc import Iterator
from fakes import NS
from typing import Any, cast

import pytest
from pydantic import ValidationError

from pachimud import registries
from pachimud.character.character import Character
from pachimud.extras.favor.balance import balance
from pachimud.extras import favor as extension_module
from pachimud.extras.favor import service as favor
from pachimud.extras.favor.schema import Deity, DeityFile
from pachimud.trigger.registry import ACTIONS, CONDITIONS


@pytest.fixture(autouse=True)
def extension() -> Iterator[None]:
    """L'estensione accesa per il test; a fine test i registri tornano come prima."""
    snap = registries.snapshot()
    for name in ("commands", "specs", "triggers"):
        importlib.reload(importlib.import_module(f"pachimud.extras.favor.{name}"))
    extension_module.register()
    yield
    registries.restore(snap)


def cmd() -> Any:
    """Il modulo dei comandi, importato solo con l'estensione accesa (a livello di modulo registrerebbe i comandi per tutti i test)."""
    return importlib.import_module("pachimud.extras.favor.commands")


SUN = {"id": "sole", "name": "Il Sole", "alignment": "good", "enemies": [77], "allies": [78], "liked": ["WEAPON"],
       "gifts": [{"favor": 10, "affect": "BLESS", "duration": 12, "mods": {"hitroll": 2}}, {"favor": -50, "affect": "CURSE", "mods": {"hitroll": -3}}]}


def _pg(world: Any, room: Any, name: str = "Bo") -> tuple[Character, list[str]]:
    said: list[str] = []
    pl = type("Pl", (), {"language": "en", "t": lambda s, k, **a: k + "".join(f" {v}" for v in a.values()), "send_message": said.append,
                         "tell": lambda s, *lines: said.extend(lines)})()
    c = Character(srv=world, name=name, hit_points_current=10, hit_points_max=10, player=cast(Any, pl))
    c.room = room
    world.pcs[name] = NS(character=c)
    return c, said


@pytest.fixture
def world_pg(fake_world: Any, monkeypatch: pytest.MonkeyPatch) -> tuple[Character, list[str], Any]:
    """Un mondo con la divinita' `sole`, un giocatore e un altare dove si trova."""
    world, room, _ = fake_world
    world.pcs, world.zone_manager = {}, NS(rooms=NS(ext={}))
    favor.deities(world)["sole"] = Deity.model_validate(SUN)
    c, said = _pg(world, room)
    monkeypatch.setattr(cmd(), "spec_of", lambda kind, r: "altare")
    return c, said, world


def _victim(alignment: int = 0, vnum: int = 1) -> Any:
    return NS(is_mob=True, alignment=alignment, vnum=vnum, is_affected=lambda a: False)


def test_schema_rifiuta_dono_a_zero_e_id_con_spazi() -> None:
    with pytest.raises(ValidationError):
        Deity.model_validate({**SUN, "gifts": [{"favor": 0, "affect": "BLESS"}]})
    with pytest.raises(ValidationError):
        Deity.model_validate({**SUN, "id": "con spazio"})


def test_devote_sceglie_solo_all_altare_e_cambiare_azzera(world_pg: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    c, said, world = world_pg
    monkeypatch.setattr(cmd(), "spec_of", lambda kind, r: None)
    cmd().devote(c, "sole")
    assert favor.deity_of(c) is None and "errors.not_here" in said[-1]
    monkeypatch.setattr(cmd(), "spec_of", lambda kind, r: "altare")
    cmd().devote(c, "sole")
    assert favor.deity_of(c).id == "sole"  # type: ignore[union-attr]
    favor.change(c, 30)
    cmd().devote(c, "sole")
    assert favor.favor_of(c) == 30 and "devote.same" in said[-1]
    cmd().devote(c, "nessuno")
    assert favor.deity_of(c) is None and favor.favor_of(c) == 0
    cmd().devote(c, "ignoto")
    assert "devote.unknown" in said[-1]


def test_il_favore_resta_nei_limiti_e_senza_dio_non_cambia(world_pg: Any) -> None:
    c, _, _ = world_pg
    assert favor.change(c, 5) == 0
    favor.choose(c, favor.deities(c.srv)["sole"])
    assert favor.change(c, 5000) == balance.limit and favor.favor_of(c) == balance.limit
    assert favor.change(c, -5000) == -2 * balance.limit and favor.favor_of(c) == -balance.limit


def test_offerta_vale_costo_su_cento_il_doppio_se_gradito_e_ha_attesa(world_pg: Any) -> None:
    c, said, _ = world_pg
    favor.choose(c, favor.deities(c.srv)["sole"])
    sword = NS(keywords="spada", cost=700, short_description="una spada", proto=NS(object_type="WEAPON"))
    rock = NS(keywords="sasso", cost=10_000, short_description="un sasso", proto=NS(object_type="ROCK"))
    c.inventory.extend([sword, rock])
    assert favor.offer_value(sword, favor.deity_of(c)) == 14  # type: ignore[arg-type]
    assert favor.offer_value(rock, favor.deity_of(c)) == balance.offer_max  # type: ignore[arg-type]
    cmd().tribute(c, "spada")
    assert favor.favor_of(c) == 14 and sword not in c.inventory
    cmd().tribute(c, "sasso")
    assert favor.favor_of(c) == 14 and rock in c.inventory and "tribute.wait" in said[-1]
    c.ext["favor"].offered_at -= balance.offer_wait
    cmd().tribute(c, "sasso")
    assert favor.favor_of(c) == 34


def test_invoke_applica_doni_e_maledizioni_secondo_il_favore(world_pg: Any) -> None:
    c, said, _ = world_pg
    favor.choose(c, favor.deities(c.srv)["sole"])
    cmd().invoke(c)
    assert "invoke.nothing" in said[-1] and "BLESS" not in c.affects
    favor.change(c, 10)
    assert [g.affect for g in favor.gifts_for(c)] == ["BLESS"]
    cmd().invoke(c)
    assert "BLESS" in c.affects and "CURSE" not in c.affects
    favor.change(c, -100)  # -90
    assert [g.affect for g in favor.gifts_for(c)] == ["CURSE"]


def test_uccisioni_cambiano_il_favore_secondo_allineamento_e_vnum(world_pg: Any) -> None:
    c, _, _ = world_pg
    favor.choose(c, favor.deities(c.srv)["sole"])
    favor.on_kill(c, _victim(alignment=-800))
    assert favor.favor_of(c) == balance.kill_enemy
    favor.on_kill(c, _victim(alignment=800))
    assert favor.favor_of(c) == balance.kill_enemy + balance.kill_ally
    favor.on_kill(c, _victim(alignment=0, vnum=77))
    favor.on_kill(c, _victim(alignment=0, vnum=1))
    assert favor.favor_of(c) == 2 * balance.kill_enemy + balance.kill_ally
    favor.on_kill(c, NS(is_mob=False, alignment=-800, vnum=0))  # un giocatore ucciso non conta
    assert favor.favor_of(c) == 2 * balance.kill_enemy + balance.kill_ally


def test_ogni_ora_il_favore_si_avvicina_a_zero(world_pg: Any) -> None:
    c, _, world = world_pg
    favor.choose(c, favor.deities(world)["sole"])
    favor.change(c, 2)
    favor.hour(world)
    favor.hour(world)
    favor.hour(world)
    assert favor.favor_of(c) == 0
    favor.change(c, -2)
    favor.hour(world)
    assert favor.favor_of(c) == -1


def test_condizioni_e_azione_dei_trigger(world_pg: Any) -> None:
    c, _, world = world_pg
    ctx: Any = NS(srv=world, owner=NS(srv=world))
    cond_pc, cond_profile, mpfavor = CONDITIONS["isfavorpc"], CONDITIONS["isfavorprofile"], ACTIONS["mpfavor"]
    assert cond_profile("none", ctx, c) and not cond_profile("sole", ctx, c) and cond_pc("== 0", ctx, c)
    favor.choose(c, favor.deities(world)["sole"])
    mpfavor(["Bo", "25"], ctx)
    assert cond_pc("> 20", ctx, c) and not cond_pc("> 30", ctx, c) and cond_profile(["luna", "sole"], ctx, c)
    mpfavor(["bo", "-40"], ctx)
    assert favor.favor_of(c) == -15 and not cond_profile("none", ctx, c)
    mpfavor(["Nessuno", "5"], ctx)
    mpfavor(["Bo"], ctx)
    assert not cond_pc("> 0", ctx, NS(player=None))


def test_validate_segnala_riferimenti_e_doppioni(tmp_path: Any) -> None:
    from pachimud.extras.favor.check import check_deities

    found: list[str] = []
    report: Any = NS(add=lambda level, code, *a: found.append(code))
    bad = {**SUN, "liked": ["NON_C_E"], "gifts": [{"favor": 5, "affect": "A"}, {"favor": 5, "affect": "B"}]}
    data = DeityFile.model_validate({"deities": [bad, bad]})
    f = tmp_path / "deities.yaml"
    f.write_text("deities: []\n")
    check_deities(report, [(data, f, None)], {}, {}, {})
    assert {"deity-duplicate", "deity-mob-missing", "deity-type-unknown", "deity-gift-duplicate"} <= set(found)
    found.clear()
    check_deities(report, [(DeityFile.model_validate({"deities": [{**SUN, "liked": ["WEAPON"]}]}), f, None)], {77: 1, 78: 1}, {}, {})
    assert found == []


def test_vincolo_di_allineamento_alla_scelta_e_spostamento_con_le_uccisioni(world_pg: Any) -> None:
    c, said, world = world_pg
    favor.deities(world)["ombra"] = Deity.model_validate({"id": "ombra", "name": "L'Ombra", "alignment": "evil", "max_alignment": -350, "drift": 10})
    c.alignment = 0
    cmd().devote(c, "ombra")
    assert favor.deity_of(c) is None and "devote.refused" in said[-1]
    c.alignment = -400
    cmd().devote(c, "ombra")
    assert favor.deity_of(c).id == "ombra"  # type: ignore[union-attr]
    favor.on_kill(c, _victim(alignment=800))  # buono ucciso: gradito, allineamento verso il male
    assert c.alignment == -410 and favor.favor_of(c) == balance.kill_enemy
    favor.on_kill(c, _victim(alignment=-800))  # malvagio ucciso: sgradito, allineamento verso il bene
    assert c.alignment == -400
    c.alignment = -995
    favor.on_kill(c, _victim(alignment=800))
    assert c.alignment == -1000
    with pytest.raises(ValidationError):
        Deity.model_validate({**SUN, "min_alignment": 10, "max_alignment": 0})
