"""I giocatori collegati: i loro personaggi e la ricerca per nome (funziona anche con i finti dei test: basta `srv.pcs`)."""

from typing import Any


def online_characters(srv: Any) -> list[Any]:
    """I personaggi dei giocatori collegati ora (una fotografia: si puo' modificare `srv.pcs` mentre la si scorre)."""
    return [c for p in list(getattr(srv, "pcs", {}).values()) if (c := getattr(p, "character", None)) is not None]


def find_online(srv: Any, name: str, prefix: bool = False) -> Any | None:
    """Il personaggio collegato di nome `name` (maiuscole indifferenti); con `prefix` basta l'inizio del nome. `None` se non c'e'."""
    wanted = name.lower()
    return next((c for c in online_characters(srv) if (c.name.lower().startswith(wanted) if prefix else c.name.lower() == wanted)), None)
