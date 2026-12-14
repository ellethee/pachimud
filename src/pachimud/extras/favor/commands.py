"""Favore divino: `devote` (`devoto`), `tribute` (`tributo`, `sacrifica`) e `invoke` (`invoca`, `prega`), all'altare.

Le regole stanno in `service.py`; i nomi italiani sono alias in `aliases` del decoratore. `pray` e `sacrifice` esistono gia' (preghiera agli Immortali, rune)."""

from __future__ import annotations

import time

from pachimud.api import command, find_item
from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.favor import service as favor
from pachimud.spec.registry import spec_of

GROUP = "favor"
GROUP_DESCRIPTION = "Favore divino"
P = f"commands.{GROUP}"


def _player(ch: Creature) -> Character | None:
    return ch if isinstance(ch, Character) and ch.player is not None else None


def _at_altar(ch: Character) -> bool:
    """Falso (e avvisa) se `ch` non e' in una stanza con la spec `altare`."""
    if spec_of("room", ch.room) != "altare":
        ch.message(ch.t(f"{P}.errors.not_here"))
        return False
    return True


def _deity(ch: Character):  # noqa: ANN202
    """La divinita' servita, o avvisa e ritorna `None`."""
    if (deity := favor.deity_of(ch)) is None:
        ch.message(ch.t(f"{P}.errors.no_deity"))
    return deity


@command("devote", aliases=("devoto",), min_position=Position.RESTING)
def devote(character: Creature, *words: str) -> None:
    """Senza argomenti mostra la divinita' che servi e il tuo favore; con un nome la scegli (all'altare, il favore riparte da 0); `none` la abbandona.
    usage: devote [<dio>|none]
    """
    if (ch := _player(character)) is None:
        return
    srv_deities = favor.deities(ch.srv)
    if not words:
        deity = favor.deity_of(ch)
        ch.tell(*(
            [ch.t(f"{P}.devote.none"), *(f"  {d.id}: {d.name}" for d in srv_deities.values())] if deity is None else
            [ch.t(f"{P}.devote.status", deity=deity.name, favor=favor.favor_of(ch))]
        ))
    elif words[0].lower() in ("none", "nessuno"):
        if favor.deity_of(ch) is None:
            ch.message(ch.t(f"{P}.errors.no_deity"))
        else:
            favor.choose(ch, None)
            ch.message(ch.t(f"{P}.devote.left"))
    elif (deity := srv_deities.get(words[0].lower())) is None:
        ch.message(ch.t(f"{P}.devote.unknown", name=words[0]))
    elif _at_altar(ch):
        if favor.deity_of(ch) is deity:
            ch.message(ch.t(f"{P}.devote.same", deity=deity.name))
            return
        if not favor.allowed(ch, deity):
            ch.message(ch.t(f"{P}.devote.refused", deity=deity.name))
            return
        favor.choose(ch, deity)
        ch.message(ch.t(f"{P}.devote.chosen", deity=deity.name))


@command("tribute", aliases=("tributo", "sacrifica"), min_position=Position.RESTING)
def tribute(character: Creature, *words: str) -> None:
    """Offri un oggetto alla tua divinita' sull'altare: vale `costo/100` di favore (1-20, doppio per i tipi graditi) e puoi farlo ogni 10 minuti.
    usage: tribute <oggetto>
    """
    if (ch := _player(character)) is None or not _at_altar(ch) or (deity := _deity(ch)) is None:
        return
    if not words:
        ch.message(ch.t(f"{P}.tribute.what"))
    elif (item := find_item(ch.inventory, words[0])) is None:
        ch.message(ch.t(f"{P}.tribute.nothing"))
    elif left := favor.wait_left(ch):
        ch.message(ch.t(f"{P}.tribute.wait", minutes=(left + 59) // 60))
    else:
        value = favor.offer_value(item, deity)
        ch.inventory.remove(item)
        ch.ext["favor"].offered_at = time.time()
        gained = favor.change(ch, value)
        ch.qrm(to_me=f"{P}.tribute.me", to_room=f"{P}.tribute.room", params={"what": item.short_description, "deity": deity.name, "favor": gained})


@command("invoke", aliases=("invoca", "prega"), min_position=Position.RESTING)
def invoke(character: Creature, *words: str) -> None:
    """Invoca la tua divinita' sull'altare: ti da' i doni che il tuo favore merita (o le sue maledizioni, se l'hai fatta arrabbiare).
    usage: invoke
    """
    if (ch := _player(character)) is None or not _at_altar(ch) or (deity := _deity(ch)) is None:
        return
    if not (gifts := favor.invoke(ch)):
        ch.message(ch.t(f"{P}.invoke.nothing", deity=deity.name))
        return
    ch.tell(ch.t(f"{P}.invoke.header", deity=deity.name), *(ch.t(f"{P}.invoke.line", affect=g.affect.lower()) for g in gifts))
