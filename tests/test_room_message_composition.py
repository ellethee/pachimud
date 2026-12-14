"""F12.12C, prestazioni: i messaggi alla stanza (`Room.echo`, `fight.messages.send`) si compongono una volta per lingua e per
«come lo vede» il destinatario, non una volta per destinatario. Il testo che ognuno riceve non cambia: qui si confronta con la
composizione ingenua, destinatario per destinatario, fatta come prima dell'ottimizzazione."""

from pathlib import Path
from types import SimpleNamespace as NS
from typing import Any

import pytest
import yaml

from pachimud.character.character import Character
from pachimud.character.enums import Sex
from pachimud.fight import messages
from pachimud.mob.mob import Mob
from pachimud.server.pachimud_server import PachimudServer
from pachimud.server.player import Player
from pachimud.zone.room.room import Room, seen_as

REPO = Path(__file__).parent.parent
ROOM_VNUM = 400000


class FakePlayer:
    """Il minimo di `Player` che serve a `Creature.message`/`t`: lingua, `t` vero, i testi ricevuti."""

    t = Player.t

    def __init__(self, server: PachimudServer, language: str) -> None:
        self.server, self.language, self.received = server, language, []

    def send_message(self, text: str) -> None:
        self.received.append(text)


class Crowd(NS):
    """Una stanza con chi agisce, chi subisce e vari spettatori (lingue, sesso, vista, mob, link dead)."""

    server: PachimudServer
    room: Room
    actor: Character
    victim: Character
    viewers: list[Any]
    heard_by_mobs: dict[int, list[str]]


@pytest.fixture
def crowd(tmp_path: Path, make_cfg: Any, monkeypatch: pytest.MonkeyPatch) -> Crowd:
    srv = PachimudServer(make_cfg())
    srv.zone_manager.load_zone_by_room(ROOM_VNUM)
    room = srv.room(ROOM_VNUM)
    monkeypatch.setattr("pachimud.character.light.is_dark", lambda room: False)  # la stanza e' illuminata a ogni ora: vedono tutti tranne i ciechi
    heard: dict[int, list[str]] = {}
    monkeypatch.setattr("pachimud.trigger.engine.act", lambda mob, text: heard.setdefault(id(mob), []).append(text))
    chars: list[Any] = []

    def pc(name: str, lang: str, sex: Sex = Sex.MALE, blind: bool = False) -> Character:
        c = Character(srv=srv, name=name, sex=sex)
        c.player = FakePlayer(srv, lang)  # type: ignore[assignment]
        if blind:
            c.affects["BLIND"] = 5
        c.room = room
        chars.append(c)
        return c

    actor, victim = pc("Attore", "it"), pc("Vittima", "en", Sex.FEMALE)
    pc("Ada", "it", Sex.FEMALE)
    pc("Bruno", "it")
    pc("Cieco", "it", blind=True)
    pc("Dora", "en", Sex.FEMALE)
    pc("Ezio", "en")
    pc("Blind", "en", blind=True)
    listener = Mob(srv=srv, name="spia", is_mob=True, hit_points_current=5, hit_points_max=5)
    listener.triggers = [object()]  # type: ignore[attr-defined]
    listener.room = room
    deaf = Mob(srv=srv, name="sordo", is_mob=True, hit_points_current=5, hit_points_max=5, level=3)
    deaf.room = room
    linkdead = Character(srv=srv, name="Perso", sex=Sex.MALE)
    linkdead.room = room
    return Crowd(server=srv, room=room, actor=actor, victim=victim, viewers=[*chars, listener, deaf, linkdead], heard_by_mobs=heard)


def received(c: Any, crowd: Crowd) -> list[str]:
    """I testi arrivati a `c` finora (giocatore: `received`; mob con trigger: quello che ha sentito `act`)."""
    return list(c.player.received) if c.player else list(crowd.heard_by_mobs.get(id(c), []))


def snapshot(crowd: Crowd) -> list[list[str]]:
    """Cosa ha ricevuto ognuno degli spettatori, nell'ordine di `crowd.viewers`; azzera."""
    out = [received(c, crowd) for c in crowd.viewers]
    for c in crowd.viewers:
        if c.player:
            c.player.received.clear()
    crowd.heard_by_mobs.clear()
    return out


def naive_echo(room: Room, key: str, exclude: tuple[Any, ...] = (), include: tuple[Any, ...] = (), actor: Any = None, **params: Any) -> None:
    """`Room.echo` com'era prima: un testo composto per ogni destinatario."""
    for obj in (c for c in room.characters_present if ((c not in exclude) or c in include) and getattr(c, "receives_messages", True)):
        args = params
        if "direction" in params:
            args = {**params, "direction": obj.t(f"directions.{params['direction']}")}
        if actor is not None and actor is not obj:
            args = {**args, **{k: seen_as(obj, actor) for k in ("player", "sender") if k in args}}
        obj.message(obj.t(key, **args))


def naive_send(ch: Any, victim: Any, dam: int, attack: str = "hit", far: bool = False, *, loc: str) -> None:
    """`fight.messages.send` com'era prima: un testo composto per ogni destinatario (con il punto colpito `loc`)."""
    lvl = messages.level(dam)
    viewers = [ch, *(c for c in victim.room.characters_present if c is not ch)] if far else ch.room.characters_present
    for viewer in viewers:
        if not getattr(viewer, "receives_messages", True):
            continue
        who = "you" if viewer is ch else "victim" if viewer is victim else "room"
        viewer.message(viewer.t(
            f"fight.dam.{lvl}.{who}", player=seen_as(viewer, ch), target=seen_as(viewer, victim),
            target_gender=victim.gender, verb3=viewer.t(f"fight.attack.{attack}.verb3"),
            verb2=viewer.t(f"fight.attack.{attack}.verb2"), noun=viewer.t(f"fight.attack.{attack}.noun"),
            loc=viewer.t(f"fight.hitloc.{loc}"),
        ))


ECHOES = [
    ("commands.movement.move.room.left", {"player": "Attore", "direction": "north"}),
    ("trap.hit_room.pierce", {"player": "Attore", "player_gender": "female", "trap": "una trappola"}),  # `{player_sexend}`
    ("trap.hit_me.pierce", {"trap": "una trappola"}),  # `{sexend}` del destinatario: dipende da chi legge
    ("no.such.key", {"player": "Attore"}),  # chiave mancante: la chiave stessa, come prima
]


@pytest.mark.parametrize(("key", "params"), ECHOES)
def test_echo_da_gli_stessi_testi_della_composizione_per_destinatario(crowd: Crowd, key: str, params: dict[str, Any]) -> None:
    snapshot(crowd)
    for actor, exclude in ((None, ()), (crowd.actor, (crowd.actor,)), (crowd.actor, ())):
        naive_echo(crowd.room, key, exclude=exclude, actor=actor, **params)
        expected = snapshot(crowd)
        crowd.room.echo(key, exclude=exclude, actor=actor, **params)
        assert snapshot(crowd) == expected
    assert any(expected)  # qualcuno ha ricevuto qualcosa


def test_echo_un_cieco_vede_qualcuno_e_chi_vede_il_nome(crowd: Crowd) -> None:
    """Pin letterale: il nome di chi agisce dipende da chi legge (e dalla sua lingua)."""
    crowd.room.echo("commands.movement.move.room.left", exclude=(crowd.actor,), actor=crowd.actor, player="Attore", direction="north")
    got = {c.name: received(c, crowd) for c in crowd.viewers if c.player}
    assert "Attore" in got["Ada"][0] and "Attore" in got["Dora"][0]
    assert "Attore" not in got["Cieco"][0] and "Attore" not in got["Blind"][0]
    assert got["Cieco"][0] != got["Blind"][0]  # lingue diverse: "qualcuno" / "someone"
    assert got["Ada"][0] != got["Dora"][0]
    assert not got["Attore"]


def test_send_da_gli_stessi_testi_della_composizione_per_destinatario(crowd: Crowd, monkeypatch: pytest.MonkeyPatch) -> None:
    snapshot(crowd)
    for dam, attack, far in ((0, "hit", False), (7, "slash", False), (30, "pierce", False), (7, "hit", True)):
        loc = messages.hit_location()
        naive_send(crowd.actor, crowd.victim, dam, attack, far, loc=loc)
        expected = snapshot(crowd)
        monkeypatch.setattr(messages, "hit_location", lambda loc=loc: loc)
        messages.send(crowd.actor, crowd.victim, dam, attack, far)
        assert snapshot(crowd) == expected
    assert any(expected)


def test_la_composizione_e_una_per_lingua_e_visibilita(crowd: Crowd, monkeypatch: pytest.MonkeyPatch) -> None:
    """Il punto dell'ottimizzazione: con 6 giocatori e 2 mob in ascolto le traduzioni non si ripetono per ognuno."""
    from pachimud.i18n.translator import Translator

    calls: list[str] = []
    original = Translator.t

    def counting(self: Translator, key: str, lang: str | None = None, **args: Any) -> str:
        calls.append(key)
        return original(self, key, lang, **args)

    monkeypatch.setattr(Translator, "t", counting)
    crowd.room.echo("commands.movement.move.room.left", exclude=(crowd.actor,), actor=crowd.actor, player="Attore", direction="north")
    assert calls.count("commands.movement.move.room.left") <= 5  # (it, en) x (vede, non vede) + il mob con trigger (lingua predefinita)
    calls.clear()
    messages.send(crowd.actor, crowd.victim, 7, "slash")
    assert sum(k.startswith("fight.dam.") for k in calls) <= 8  # (lingua) x (chi colpisce, vittima, stanza) x (vede o no)


def test_i_testi_che_usano_i_dati_di_chi_legge_non_si_riusano() -> None:
    from pachimud.i18n.translator import Translator

    tr = Translator({"it": {"a": "Ciao {player}", "b": "Sei punt{sexend}", "c": "{me} dice {my_target}", "d": "{menu}"}}, "it")
    assert [tr.viewer_specific(k, "it") for k in "abcd"] == [False, True, True, False]
    assert tr.viewer_specific("manca", "it") and tr.viewer_specific("skill:x.y", "it")
    assert not tr.viewer_specific("a", "en")  # lingua senza catalogo: cade sulla predefinita
