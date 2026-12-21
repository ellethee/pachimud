"""`Comm.Channel.*` (standard IRE): cio' che si dice sui canali, nel formato che un client sa smistare in finestre.

`Comm.Channel.Text {talker, channel, text}`: `channel` e' l'id del canale (`say`, `shout`, `gossip`, `auction`, `commune`; per i messaggi
privati `tell <Nome>`, con il nome dell'altro); `text` e' la riga come la legge il giocatore, senza codici di colore.
`Comm.Channel.List`: `[{name, caption, command}]` dei canali che questo giocatore puo' usare."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.character.saving import is_immortal
from pachimud.server.colors import strip_colors

if TYPE_CHECKING:
    from pachimud.character.creature import Creature
    from pachimud.server.player import Player

CHANNELS = ("say", "tell", "shout", "gossip", "auction")
"""I canali di tutti; `commune` si aggiunge per gli immortali."""


def send_text(listener: Creature, channel: str, talker: str, line: str) -> None:
    """Manda a `listener` (se e' un giocatore che ha chiesto `Comm.Channel`) la riga `line` detta da `talker` sul canale `channel`."""
    if player := getattr(listener, "player", None):
        player.send_gmcp("Comm.Channel.Text", {"talker": talker, "channel": channel, "text": strip_colors(line)})


def channel_list(player: Player) -> list[dict[str, Any]]:
    """`Comm.Channel.List`: i canali del personaggio, con il titolo nella sua lingua; `command` e' il comando che lo usa."""
    names = CHANNELS + (("commune",) if is_immortal(player.character) else ())
    return [{"name": name, "caption": player.t(f"gmcp.channel.{name}"), "command": name} for name in names]
