"""Comandi degli immortali: goto, at, transfer, force, purge, restore, slay, stealth, bamfin."""

from types import SimpleNamespace as NS
from typing import Any

from pachimud.character.character import Character
from pachimud.command import wiz
from pachimud.command.registry import COMMANDS


def person(room: Any, name: str, srv: Any, level: int = 1, **kw: Any) -> tuple[Character, list[str]]:
    got: list[str] = []
    player = NS(language="en", server=srv, t=lambda key, **a: f"{key} {a}" if a else key, close=lambda: None, show_room=lambda **_: None,
                send_message=got.append, tell=lambda *lines: got.extend(lines), writelines=lambda *l: got.extend(l))
    c = Character(srv=srv, name=name, hit_points_current=10, hit_points_max=50, mana_current=1, mana_max=20,  # type: ignore[arg-type]
                  move_current=1, move_max=20, player=player, class_levels={"warrior": level}, **kw)  # type: ignore[arg-type]
    c.room = room
    room.characters_present.append(c)
    srv.pcs[name] = NS(character=c, writer=None)
    return c, got


def keys(lines: list[str]) -> list[str]:
    return [line.split(" ", 1)[0] for line in lines]


def setup(fake_world: Any) -> tuple[Any, Any, Any]:
    w, room, other = fake_world
    w.pcs, w.mobs = {}, {}
    for r in (room, other):
        r.flags = []
    return w, room, other


def test_i_comandi_degli_immortali_richiedono_il_livello() -> None:
    assert COMMANDS["goto"].min_level == 51 and COMMANDS["force"].min_level == 55 and COMMANDS["restore"].min_level == 54


def test_goto_porta_nella_stanza_o_da_un_giocatore(fake_world: Any) -> None:
    w, room, other = setup(fake_world)
    god, said = person(room, "Dio", w, level=51)
    pg, _ = person(other, "Pg", w)
    wiz.goto(god, "Pg")
    assert god.room is other
    wiz.goto(god, "999")
    assert keys(said)[-1] == "commands.wiz.goto.no_room"


def test_transfer_e_restore(fake_world: Any) -> None:
    w, room, other = setup(fake_world)
    god, _ = person(room, "Dio", w, level=54)
    pg, said_pg = person(other, "Pg", w)
    wiz.transfer(god, "Pg")
    assert pg.room is room
    wiz.restore(god, "Pg")
    assert (pg.hit_points_current, pg.mana_current, pg.move_current) == (50, 20, 20) and pg.hunger == 24


def test_force_non_vale_su_chi_e_piu_in_alto(fake_world: Any) -> None:
    w, room, _ = setup(fake_world)
    god, said = person(room, "Dio", w, level=55)
    boss, _ = person(room, "Boss", w, level=58)
    wiz.force(god, "Boss", "sit")
    assert keys(said)[0] == "commands.wiz.force.cannot"


def test_stealth_e_bamfin(fake_world: Any) -> None:
    w, room, _ = setup(fake_world)
    god, said = person(room, "Dio", w, level=51)
    wiz.stealth(god)
    wiz.bamfin(god, "arriva", "$n")
    assert god.preferences == ["stealth"] and god.poofin == "arriva $n"  # type: ignore[attr-defined]


def test_invisible_e_freeze(fake_world: Any) -> None:
    from pachimud.zone.room.room import can_see

    w, room, _ = setup(fake_world)
    god, _ = person(room, "Dio", w, level=55)
    pg, said_pg = person(room, "Pg", w, level=10)
    assert can_see(pg, god)
    wiz.invisible(god)
    assert not can_see(pg, god) and can_see(god, pg)
    wiz.freeze(god, "Pg")
    assert wiz.frozen(pg, COMMANDS["look"], []) and keys(said_pg)[-1] == "commands.wiz.freeze.blocked"
    wiz.freeze(god, "Pg")
    assert not wiz.frozen(pg, COMMANDS["look"], [])


def test_shutdown_conto_alla_rovescia_ripete_l_avviso_poi_ferma_il_gioco(fake_world: Any, monkeypatch: Any) -> None:
    """`shutdown reboot 2` con un solo avviso intermedio (a 1 s): annuncio subito, a 1 s, poi il riavvio (`stop_event`)."""
    import asyncio

    w, room, _ = setup(fake_world)
    god, said = person(room, "Dio", w, level=58)
    w.shutdown_countdown, w.reboot = None, False
    monkeypatch.setattr(wiz, "COUNTDOWN_MARKS", (1,))

    async def run() -> bool:
        w.stop_event = asyncio.Event()
        wiz.shutdown(god, "reboot", "2")
        await w.shutdown_countdown
        return w.stop_event.is_set()

    assert asyncio.run(run()) and w.reboot and w.shutdown_countdown is None
    assert keys(said) == ["commands.wiz.shutdown.reboot_in", "commands.wiz.shutdown.reboot_in", "commands.wiz.shutdown.reboot"]
    assert "'seconds': 2" in said[0] and "'seconds': 1" in said[1] and "'name': 'Dio'" in said[2]
