"""Le linee dei trasporti pubblici in funzione: letta una volta per server, il mezzo si sposta di fermata in fermata ogni
`stop_seconds` secondi (`tick`, un giro al secondo) e chi e' alla fermata puo' salire (`board`), scendere (`alight`) e leggere la linea
(`route`). Il mezzo e' una stanza (flag `TRANSPORT`) e chi e' dentro viaggia con lei; non e' un'uscita: si sale con `enter carrozza`
(o `battello`) e si scende con `leave`. Il percorso e' un andata e ritorno tra la prima e l'ultima fermata. Con `travel`/`legs` il
mezzo resta in viaggio fra due fermate (non si sale ne' si scende); con `hours` fuori orario finisce la corsa e si ferma al capolinea."""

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
    transit: int = 0
    """Secondi di viaggio che restano; 0: il mezzo e' fermo alla fermata `stop`."""
    parked: bool = False
    """Fermo al capolinea perche' fuori orario."""

    @property
    def stop(self) -> int:
        """Il vnum della fermata a cui il mezzo e' fermo."""
        return self.proto.stops[self.index]

    @property
    def next_index(self) -> int:
        """L'indice della fermata dopo (all'ultima si fa dietrofront)."""
        return self.index + (self.step if 0 <= self.index + self.step < len(self.proto.stops) else -self.step)

    @property
    def leg_seconds(self) -> int:
        """I secondi di viaggio della prossima tratta."""
        return self.proto.legs[min(self.index, self.next_index)] if self.proto.legs else self.proto.travel

    @property
    def at_terminus(self) -> bool:
        """Il mezzo e' alla prima o all'ultima fermata."""
        return self.index in (0, len(self.proto.stops) - 1)

    def advance(self) -> None:
        """Il mezzo arriva alla fermata dopo (all'ultima fa dietrofront) e vi resta `stop_seconds` secondi."""
        nxt = self.next_index
        self.step = nxt - self.index
        self.index = nxt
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


def in_service(srv: Any, line: Line) -> bool:
    """La linea e' in orario di servizio (senza `hours` sempre)."""
    return line.proto.hours is None or line.proto.hours.covers(srv.game_time().hours)


def _arrive(srv: Any, line: Line) -> None:
    """Il mezzo entra nella fermata dopo."""
    line.advance()
    name, stop = line.proto.name, srv.room(line.stop)
    _echo(srv, line.stop, "arrives", name=name)
    _echo(srv, line.proto.vehicle_room, "stopped", name=name, stop=stop.name if stop else line.stop)


def tick(srv: Any) -> None:
    """Un secondo: chi e' in viaggio si avvicina alla fermata, chi ha finito la sosta parte; chi e' a bordo e chi aspetta alle due
    fermate lo sente. Fuori orario il mezzo che arriva a un capolinea ci resta."""
    for line in list(get_lines(srv).values()):
        if line.transit:
            line.transit -= 1
            if not line.transit:
                _arrive(srv, line)
            continue
        name = line.proto.name
        if line.at_terminus and not in_service(srv, line):
            if not line.parked:
                line.parked = True
                assert line.proto.hours is not None
                _echo(srv, line.proto.vehicle_room, "service_over", name=name, open=line.proto.hours.open)
            line.wait = line.proto.stop_seconds  # alla riapertura fa la sosta intera
            continue
        line.parked = False
        line.wait -= 1
        if line.wait > 0:
            continue
        _echo(srv, line.stop, "departs", name=name)
        _echo(srv, line.proto.vehicle_room, "moving", name=name)
        line.transit = line.leg_seconds
        if not line.transit:
            _arrive(srv, line)


def line_here(srv: Any, vnum: int) -> Line | None:
    """La linea che ha il mezzo fermo alla fermata `vnum`, se c'e'."""
    return next((ln for ln in get_lines(srv).values() if ln.stop == vnum and not ln.transit), None)


def line_of_vehicle(srv: Any, vnum: int) -> Line | None:
    """La linea il cui mezzo e' la stanza `vnum`, se e' una."""
    return next((ln for ln in get_lines(srv).values() if ln.proto.vehicle_room == vnum), None)


def _keywords(srv: Any, line: Line) -> frozenset[str] | list[str]:
    """Le parole con cui si sale sulla linea: le sue, o quelle del suo tipo in tutte le lingue (`words.transport.<tipo>`)."""
    return line.proto.keywords.lower().split() or srv.i18n.words(f"words.transport.{line.proto.kind}")


def board(ch: Creature, word: str) -> bool:
    """`enter <parola>` a una fermata: se la parola e' quella di un mezzo fermo qui, sale (pagando la tariffa) e ritorna `True`;
    se non e' un mezzo, `False` e il comando prosegue."""
    srv = ch.srv
    line = next((ln for ln in get_lines(srv).values() if ln.stop == ch.room.vnum and not ln.transit
                 and any(k.startswith(word.lower()) for k in _keywords(srv, ln))), None)
    if line is None:
        return False
    if not in_service(srv, line):
        assert line.proto.hours is not None
        ch.message(ch.t(f"{P}.closed", name=line.proto.name, open=line.proto.hours.open, close=line.proto.hours.close))
        return True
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
    """`leave` a bordo di un mezzo: scende alla fermata a cui e' (in viaggio non si scende) e ritorna `True`; fuori da un mezzo
    `False`."""
    line = line_of_vehicle(ch.srv, ch.room.vnum)
    if line is None:
        return False
    if line.transit:
        ch.message(ch.t(f"{P}.travelling"))
        return True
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
    heading = line.proto.stops[-1 if line.next_index > line.index else 0]
    room = srv.room(heading)
    out.append(ch.t(f"{P}.route.heading", stop=room.name if room else heading))
    if line.transit:
        nxt = line.proto.stops[line.next_index]
        room = srv.room(nxt)
        out.append(ch.t(f"{P}.route.travelling", stop=room.name if room else nxt, seconds=line.transit))
    if line.proto.hours is not None:
        out.append(ch.t(f"{P}.route.hours", open=line.proto.hours.open, close=line.proto.hours.close))
    return out
