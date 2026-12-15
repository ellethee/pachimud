"""I giocatori collegati: i loro personaggi, la ricerca per nome, i membri di un clan e lo spostamento in una stanza (funziona anche con i finti dei test: basta `srv.pcs`)."""

from typing import Any


def online_characters(srv: Any) -> list[Any]:
    """I personaggi dei giocatori collegati ora (una fotografia: si puo' modificare `srv.pcs` mentre la si scorre)."""
    return [c for p in list(getattr(srv, "pcs", {}).values()) if (c := getattr(p, "character", None)) is not None]


def find_online(srv: Any, name: str, prefix: bool = False) -> Any | None:
    """Il personaggio collegato di nome `name` (maiuscole indifferenti); con `prefix` basta l'inizio del nome. `None` se non c'e'."""
    wanted = name.lower()
    return next((c for c in online_characters(srv) if (c.name.lower().startswith(wanted) if prefix else c.name.lower() == wanted)), None)


def clan_of(ch: Any) -> str | None:
    """La sigla (minuscola) del clan di `ch` (`None` per un mob o chi non ne ha)."""
    return getattr(ch, "clan_id", None)


def members_online(srv: Any, tag: str) -> list[Any]:
    """I membri connessi del clan `tag`, in ordine di nome."""
    return sorted((c for c in online_characters(srv) if clan_of(c) == tag), key=lambda c: c.name)


def send_to_room(ch: Any, vnum: int) -> None:
    """Porta `ch` nella stanza `vnum` smettendo di combattere."""
    from pachimud.fight.combat import stop_all_fighting_with  # in funzione: rompe un ciclo di import

    stop_all_fighting_with(ch)
    ch.fighting = None
    ch.move_to_room(vnum)
