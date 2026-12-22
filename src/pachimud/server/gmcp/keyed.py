"""Le liste del GMCP con aggiunte e rimozioni (`Char.Items`, `Char.Equipment`): un solo confronto per tutte.

Al primo invio, e a ogni richiesta del client, parte `<Pacchetto>.List` con tutte le righe; poi, a ogni giro, solo la differenza:
`.Add` (riga nuova), `.Update` (riga cambiata), `.Remove` (riga sparita). L'ultimo elenco inviato sta in `Player.gmcp_sent[key]`."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

if TYPE_CHECKING:
    from pachimud.server.player import Player

Rows = dict[Any, dict[str, Any]]
"""Le righe di una lista: identificativo -> riga."""


def diff(old: Rows, new: Rows) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(righe aggiunte, righe cambiate, righe tolte) passando da `old` a `new`; le tolte sono come erano in `old`."""
    added = [row for key, row in new.items() if key not in old]
    updated = [row for key, row in new.items() if key in old and old[key] != row]
    removed = [row for key, row in old.items() if key not in new]
    return added, updated, removed


def send_list(
    player: Player, package: str, rows: Rows, *, key: str | None = None, head: dict[str, Any] | None = None,
    list_field: str = "items", row_field: str | None = "item", ire: str | None = None, force: bool = False,
) -> None:
    """Manda a `player` la lista `rows` di `package`: tutta (`List`) se non l'ha mai avuta o con `force` (una richiesta del client, che
    la riceve anche se non l'ha chiesta con `Core.Supports.*`), altrimenti solo cio' che e' cambiato.
    `head` sono i campi in piu' di ogni messaggio (`location`); `list_field` e' il campo di `List` con le righe; `row_field` e' quello di
    `Add`/`Update`/`Remove` con la riga (`None`: il messaggio e' la riga stessa). `key` distingue piu' liste dello stesso pacchetto.
    `ire` e' il campo che dice chi e' la riga (`name`) nella forma dello standard IRE (`Char.Defences`): `List` e' la lista nuda, non c'e' `Update`
    (una riga cambiata si rimanda con `Add`) e `Remove` e' la lista dei nomi tolti."""
    key = key or package
    head = head or {}
    old = player.gmcp_sent.get(key)
    player.gmcp_sent[key] = rows
    if old is None or force:
        player.send_gmcp(f"{package}.List", list(rows.values()) if ire else {**head, list_field: list(rows.values())}, force=force)
        return
    for name, changed in zip(("Add", "Update", "Remove"), diff(old, rows)):
        if ire:
            if name == "Remove" and changed:
                player.send_gmcp(f"{package}.Remove", [row[ire] for row in changed])
            elif changed:
                for row in changed:
                    player.send_gmcp(f"{package}.Add", row)
            continue
        for row in changed:
            player.send_gmcp(f"{package}.{name}", {**head, row_field: row} if row_field else row)


LISTS: dict[str, Callable[[Player], None]] = {}
"""Le liste del giro periodico: il pacchetto (il client deve aver chiesto la sua `.List`) -> come si manda. Ognuna si iscrive da se'."""


def sync_lists(player: Player) -> None:
    """Il giro periodico delle liste: a chi le ha chiesto manda le differenze; a chi non le vuole piu' toglie quanto ricordava (se le richiede,
    riparte la lista intera)."""
    for package, send in LISTS.items():
        if player.wants(f"{package}.List"):
            send(player)
        else:
            for key in [k for k in player.gmcp_sent if k.startswith(package)]:
                del player.gmcp_sent[key]
