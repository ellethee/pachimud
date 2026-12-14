"""Le linee dei trasporti pubblici in funzione: letta una volta per server, il mezzo si sposta di fermata in fermata ogni
`stop_seconds` secondi (`tick`, un giro al secondo) e chi e' alla fermata puo' salire (`board`), scendere (`alight`) e leggere la linea
(`route`). Il mezzo e' una stanza (flag `TRANSPORT`) e chi e' dentro viaggia con lei; non e' un'uscita: si sale con `enter carrozza`
(o `battello`) e si scende con `leave`. Il percorso e' un andata e ritorno tra la prima e l'ultima fermata."""

from __future__ import annotations

from dataclasses import dataclass
from logging import getLogger
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pachimud.config import load_yaml

from .schema import LoaderTransport, LoaderTransportsFile

if TYPE_CHECKING:
    from pachimud.character.creature import Creature

log = getLogger(__name__)
P = "transport"


@dataclass
class Line:
    """Una linea con il suo stato: dove si trova il mezzo, in che verso va e quanti secondi mancano alla partenza."""

    proto: LoaderTransport
    index: int = 0
    step: int = 1
    wait: int = 0

    @property
    def stop(self) -> int:
        """Il vnum della fermata a cui il mezzo e' fermo."""
        return self.proto.stops[self.index]

    def advance(self) -> None:
        """Il mezzo va alla fermata dopo (all'ultima fa dietrofront) e vi resta `stop_seconds` secondi."""
        if not 0 <= self.index + self.step < len(self.proto.stops):
            self.step = -self.step
        self.index += self.step
        self.wait = self.proto.stop_seconds


def load_lines(paths: list[Path]) -> dict[str, Line]:
    """Le linee dei `transport*.yaml` sotto le cartelle di zona `paths`; un file errato e' loggato e saltato (lo segnala `validate`)."""
    lines: dict[str, Line] = {}
    for path in paths:
        for file in sorted(path.rglob("transport*.yaml")):
            try:
                for proto in load_yaml(file, LoaderTransportsFile).transports:
                    lines[proto.id] = Line(proto, wait=proto.stop_seconds)
            except Exception:
                log.exception("Trasporti: file %s non letto", file)
    return lines


def get_lines(srv: Any) -> dict[str, Line]:
    """Le linee del server (`srv.transport_lines`), lette dalle zone la prima volta; `invalidate` le fa rileggere."""
    lines = getattr(srv, "transport_lines", None)
    if lines is None:
        manager = getattr(srv, "zone_manager", None)
        if manager is None:
            return {}
        if not manager.zones:
            manager.load_zones()
        lines = load_lines([p for zone in manager.zones.values() for p in zone.paths])
        srv.transport_lines = lines
    return lines


def invalidate(srv: Any) -> None:
    """Fa rileggere le linee al prossimo accesso (dopo la ricarica delle zone)."""
    srv.transport_lines = None


def _echo(srv: Any, vnum: int, key: str, **params: Any) -> None:
    """Un messaggio a chi e' nella stanza `vnum` (se esiste)."""
    room = srv.room(vnum)
    if room is not None and not room.is_void:
        room.echo(f"{P}.{key}", **params)


def tick(srv: Any) -> None:
    """Un secondo: ogni mezzo che ha finito la sosta parte per la fermata dopo; chi e' a bordo e chi aspetta alle due fermate lo sente."""
    for line in list(get_lines(srv).values()):
        line.wait -= 1
        if line.wait > 0:
            continue
        name, old = line.proto.name, line.stop
        line.advance()
        stop = srv.room(line.stop)
        _echo(srv, old, "departs", name=name)
        _echo(srv, line.proto.vehicle_room, "moving", name=name)
        _echo(srv, line.stop, "arrives", name=name)
        _echo(srv, line.proto.vehicle_room, "stopped", name=name, stop=stop.name if stop else line.stop)


def line_here(srv: Any, vnum: int) -> Line | None:
    """La linea che ha il mezzo fermo alla fermata `vnum`, se c'e'."""
    return next((ln for ln in get_lines(srv).values() if ln.stop == vnum), None)


def line_of_vehicle(srv: Any, vnum: int) -> Line | None:
    """La linea il cui mezzo e' la stanza `vnum`, se e' una."""
    return next((ln for ln in get_lines(srv).values() if ln.proto.vehicle_room == vnum), None)


def board(ch: Creature, word: str) -> bool:
    """`enter <parola>` a una fermata: se la parola e' quella di un mezzo fermo qui, sale (pagando la tariffa) e ritorna `True`;
    se non e' un mezzo, `False` e il comando prosegue."""
    srv = ch.srv
    line = next((ln for ln in get_lines(srv).values() if ln.stop == ch.room.vnum
                 and any(k.startswith(word.lower()) for k in ln.proto.keywords.split())), None)
    if line is None:
        return False
    fare = line.proto.fare
    if fare and ch.gold < fare:
        ch.message(ch.t(f"{P}.no_fare", fare=fare))
        return True
    ch.gold -= fare
    companions = [f for f in ch.followers if f.room is ch.room and f.is_standing]
    ch.room.echo(f"{P}.board.room", exclude=[ch], player=ch.name, name=line.proto.name)
    ch.move_to_room(line.proto.vehicle_room)
    for follower in companions:
        follower.move_to_room(line.proto.vehicle_room)
    return True


def alight(ch: Creature) -> bool:
    """`leave` a bordo di un mezzo: scende alla fermata a cui e' (il mezzo e' sempre a una fermata) e ritorna `True`;
    fuori da un mezzo `False`."""
    line = line_of_vehicle(ch.srv, ch.room.vnum)
    if line is None:
        return False
    stop = line.stop
    companions = [f for f in ch.followers if f.room is ch.room and f.is_standing]
    ch.move_to_room(stop)
    for follower in companions:
        follower.move_to_room(stop)
    ch.room.echo(f"{P}.alight.room", exclude=[ch], player=ch.name, name=line.proto.name)
    return True


def route_lines(ch: Creature, line: Line) -> list[str]:
    """Le righe di `percorso`: la linea, ogni fermata (con un segno su dove si trova il mezzo) e il verso di marcia."""
    srv = ch.srv
    assert srv is not None
    out = [ch.t(f"{P}.route.header", name=line.proto.name)]
    for i, vnum in enumerate(line.proto.stops):
        room = srv.room(vnum)
        out.append(ch.t(f"{P}.route.stop", mark=">" if i == line.index else " ", stop=room.name if room else vnum))
    step = line.step if 0 <= line.index + line.step < len(line.proto.stops) else -line.step
    heading = line.proto.stops[-1 if step > 0 else 0]
    room = srv.room(heading)
    out.append(ch.t(f"{P}.route.heading", stop=room.name if room else heading))
    return out
