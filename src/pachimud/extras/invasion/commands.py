"""Invasioni di zona (manuale del giocatore 9.9.4, pp. 163-164): `invasions info|statistiche|lista|compro`. `lista` e `compro` solo davanti a un
mastro fabbro (mob con `spec: fabbro`). Le regole stanno in `extras/invasion/service.py` (`docs/invasioni.md`); il nome italiano e' l'alias `aliases=`."""

from typing import Any

from pachimud.character.character import Character
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.api import command, find_item
from pachimud.extras.invasion import service, smith
from pachimud.spec.registry import spec_of

GROUP = "invasion"
GROUP_DESCRIPTION = "Invasioni di zona"
P = f"commands.{GROUP}.invasions"
SUBCOMMANDS = {"info": "info", "statistiche": "stats", "stats": "stats", "statistics": "stats", "lista": "list", "list": "list", "compro": "buy", "buy": "buy"}
"""Sottocomando (italiano o inglese) -> nome canonico."""


def _smith(ch: Creature) -> bool:
    """C'e' un mastro fabbro nella stanza; altrimenti avvisa."""
    if any(getattr(m, "is_mob", False) and spec_of("mob", m) == "fabbro" for m in ch.room.characters_present):
        return True
    ch.message(ch.t(f"{P}.errors.no_smith"))
    return False


def _reward_name(ch: Creature, vnum: int) -> str:
    """Il nome breve dell'oggetto premio (il vnum se il prototipo non e' caricato)."""
    srv: Any = ch.srv
    proto = getattr(srv.object_manager, "objects_protos", {}).get(vnum)
    return getattr(proto, "short_description", None) or f"#{vnum}"


def _info(ch: Creature) -> None:
    """I rapporti degli esploratori sulle invasioni di oggi."""
    rows = service.report(ch.srv)
    lines = [ch.t(f"{P}.info.header")]
    for event, inv in rows:
        state = {"done": "ended", "active": "active", "warned": "soon"}[event.phase]
        lines.append(ch.t(f"{P}.info.{state}", zone=inv.name if inv else event.invasion, time=service.clock(event.start)))
    if not rows:
        lines.append(ch.t(f"{P}.info.none"))
    ch.tell(*lines)


def _stats(ch: Character) -> None:
    """Gli scalpi e le invasioni del personaggio (le frazioni non si vedono: sono solo del motore)."""
    st = ch.ext["invasion"]
    ch.tell(ch.t(f"{P}.stats.header"), ch.t(f"{P}.stats.scalps", count=st.scalps), ch.t(f"{P}.stats.total", count=st.scalps_total),
            ch.t(f"{P}.stats.joined", count=st.invasions_joined))


def _list(ch: Creature) -> None:
    """I premi acquistabili."""
    rewards = service.registry(ch.srv).rewards.values()
    if not rewards:
        ch.message(ch.t(f"{P}.list.none"))
        return
    ch.tell(ch.t(f"{P}.list.header"), *(ch.t(f"{P}.list.line", id=r.id, name=_reward_name(ch, r.object), cost=r.cost) for r in rewards))


def _buy(ch: Character, words: tuple[str, ...]) -> None:
    """Spende gli scalpi per un premio e ne mette l'oggetto in inventario."""
    if not words:
        ch.message(ch.t(f"{P}.buy.usage"))
        return
    reward = service.registry(ch.srv).rewards.get(words[0].lower())
    if reward is None:
        ch.message(ch.t(f"{P}.buy.unknown"))
    elif ch.ext["invasion"].scalps < reward.cost:
        ch.message(ch.t(f"{P}.buy.not_enough", cost=reward.cost))
    else:
        try:
            srv: Any = ch.srv
            item: Any = srv.object_manager.get_new_instance(reward.object)
        except ValueError:
            ch.message(ch.t(f"{P}.buy.unknown"))
            return
        ch.ext["invasion"].scalps -= reward.cost
        ch.inventory.append(item)
        ch.message(ch.t(f"{P}.buy.bought", name=item.short_description, cost=reward.cost))


@command("invasions", min_position=Position.RESTING, aliases=("invasioni",))
def invasions(character: Creature, *words: str) -> None:
    """Le invasioni di zona: `info` (i rapporti degli esploratori), `statistiche`, e dal mastro fabbro `lista` dei premi e `compro` con gli scalpi.
    usage: invasions info|stats|list|buy [premio]
    """
    sub = SUBCOMMANDS.get(words[0].lower()) if words else None
    if sub is None:
        character.message(character.t(f"{P}.usage"))
    elif sub == "info":
        _info(character)
    elif not isinstance(character, Character) or character.player is None:
        return
    elif sub == "stats":
        _stats(character)
    elif _smith(character):
        _list(character) if sub == "list" else _buy(character, words[1:])


PS = f"commands.{GROUP}"


@command("repair", min_position=Position.STANDING, aliases=("ripara",))
def repair(character: Creature, *words: str) -> None:
    """Dal mastro fabbro, ripara a pagamento un'armatura o un'arma consumata.
    usage: repair <item>
    """
    if not words:
        character.message(character.t(f"{PS}.repair.usage"))
        return
    if not _smith(character):
        return
    item = find_item([*character.inventory, *character.equipped.values()], words[0])
    if item is None:
        character.message(character.t(f"{PS}.repair.no_item"))
        return
    outcome, price = smith.repair(character, item)
    character.message(character.t(f"{PS}.repair.{outcome}", name=item.short_description, price=price))


@command("reforge", min_position=Position.STANDING, aliases=("riforgia",))
def reforge(character: Creature, *words: str) -> None:
    """Dal mastro fabbro, riforgia a pagamento un'armatura o un'arma di livello 11 o piu' (una volta sola).
    usage: reforge <item>
    """
    if not _smith(character):
        return
    if not words:
        character.message(character.t(f"{PS}.reforge.usage"))
        return
    item = find_item([*character.inventory, *character.equipped.values()], words[0])
    if item is None:
        character.message(character.t(f"{PS}.reforge.no_item"))
        return
    outcome, price = smith.reforge(character, item)
    character.message(character.t(f"{PS}.reforge.{outcome}", name=item.short_description, price=price))


@command("eye", min_position=Position.STANDING, aliases=("occhio",))
def eye(character: Creature) -> None:
    """Dal mastro fabbro, per un po' riconosci a vista gli oggetti riforgiati (Occhio del Fabbro).
    usage: eye
    """
    if not _smith(character):
        return
    if character.is_affected(smith.EYE):
        character.message(character.t(f"{PS}.eye.already"))
        return
    outcome, price = smith.grant_eye(character)
    character.message(character.t(f"{PS}.eye.{outcome}", price=price))
