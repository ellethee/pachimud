"""`Comm.Channel.*` (standard IRE): cio' che si dice sui canali, nel formato che un client sa smistare in finestre.

`Comm.Channel.Text {talker, channel, text}`: `channel` e' l'id del canale (`say`, `shout`, `gossip`, `auction`, `commune`; per i messaggi
privati `tell <Nome>`, con il nome dell'altro); `text` e' la riga come la legge il giocatore, senza codici di colore.
`Comm.Channel.List`: `[{name, caption, command, enabled}]` dei canali che questo giocatore puo' usare; `enabled` e' falso se li ha spenti
(`nogossip`, `noauction`, `notell`, `deaf`). `Comm.Channel.Enable "<canale>"` e `Comm.Channel.Disable "<canale>"` (dal client) li riaccendono o li spengono come il comando.
`Comm.Channel.Players` (su richiesta): `[{name, channels}]` dei giocatori collegati con i canali che ascoltano."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pachimud.character.preferences import pref_flags
from pachimud.character.saving import is_immortal, max_level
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


LISTEN_FLAGS = {"shout": "deaf", "gossip": "nogossip", "auction": "noauction", "tell": "notell"}
"""Il canale -> la preferenza che lo spegne per chi lo ascolta (gli altri canali non si spengono)."""


def _channels(character: Creature) -> list[tuple[str, bool]]:
    """I canali che `character` puo' usare, ciascuno con `True` se lo ascolta."""
    names = CHANNELS + (("commune",) if is_immortal(character) else ())
    off = pref_flags(character)
    return [(name, LISTEN_FLAGS.get(name) not in off) for name in names]


def channel_list(player: Player) -> list[dict[str, Any]]:
    """`Comm.Channel.List`: i canali del personaggio, con il titolo nella sua lingua; `command` e' il comando che lo usa."""
    return [{"name": name, "caption": player.t(f"gmcp.channel.{name}"), "command": name, "enabled": on} for name, on in _channels(player.character)]


def switch(player: Player, channel: str, on: bool) -> None:
    """`Comm.Channel.Enable` (`on`) o `Comm.Channel.Disable`: accende o spegne `channel` (con lo stesso messaggio del comando che lo
    spegne e lo riaccende) e rimanda la lista. Un canale che non si spegne, o che e' gia' nello stato chiesto, non cambia nulla."""
    character = player.character
    flag = LISTEN_FLAGS.get(channel.lower())
    if flag is None or (flag not in pref_flags(character)) != (not on):
        return
    others = [p for p in pref_flags(character) if p != flag]
    character.preferences = others if on else [*others, flag]  # si riassegna: il salvataggio non vede le mutazioni
    character.message(character.t(f"commands.channels.{flag}.player.{'hear' if on else 'mute'}"))
    rows = channel_list(player)
    player.gmcp_sent["Comm.Channel.List"] = rows
    player.send_gmcp("Comm.Channel.List", rows, force=True)


def channel_players(player: Player) -> list[dict[str, Any]]:
    """`Comm.Channel.Players`: i giocatori collegati con i canali che ascoltano; chi e' invisibile per un livello piu' alto del tuo non c'e'."""
    me = player.character
    rows = []
    for other in list(getattr(player.server, "pcs", {}).values()):
        person = getattr(other, "character", None)
        if person is None or person.room.is_void or getattr(person, "invis_level", 0) > max_level(me):
            continue
        rows.append({"name": person.name, "channels": [name for name, on in _channels(person) if on]})
    return rows
