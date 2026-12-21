"""I numeri con cui il client riconosce le cose (oggetti, mostri, giocatori): uno solo per tutte, cosi' `Char.Items`, `Group.List` e
`Combat.Status` parlano delle stesse cose con gli stessi numeri. Non e' `instance_id` (0 per gli oggetti creati dal gioco; mostri e oggetti
hanno contatori separati): lo assegna questo modulo la prima volta che una cosa si mostra e vale finche' esiste in memoria."""

from __future__ import annotations

from itertools import count
from typing import Any
from weakref import ref

_IDS: dict[int, tuple[ref[Any], int]] = {}
"""`id()` della cosa -> (riferimento debole, numero). Il riferimento serve a riconoscere un `id()` riusato da un'altra cosa."""
_NEXT = count(1)


def _forget(key: int, number: int) -> None:
    """La cosa e' sparita: si toglie la voce, se non e' gia' stata presa da un'altra cosa con lo stesso `id()`."""
    if (entry := _IDS.get(key)) is not None and entry[1] == number:
        del _IDS[key]


def thing_id(thing: Any) -> int:
    """Il numero di `thing` (oggetto, creatura, giocatore); lo assegna la prima volta."""
    key = id(thing)
    if (entry := _IDS.get(key)) is not None and entry[0]() is thing:
        return entry[1]
    number = next(_NEXT)
    _IDS[key] = (ref(thing, lambda _: _forget(key, number)), number)
    return number
