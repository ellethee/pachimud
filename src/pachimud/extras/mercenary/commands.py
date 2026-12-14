"""Mercenari (manuale del giocatore 9.3): `hire` (`assoldo`) e `dismiss` (`congedo`); `list` all'agenzia e' della spec `agente_mercenari`.

I nomi italiani sono alias in `aliases` del decoratore; le regole stanno in `service.py` (`docs/mercenari.md`)."""

from pachimud.api import command
from pachimud.character.creature import Creature
from pachimud.character.enums import Position
from pachimud.extras.mercenary import service


GROUP = "mercenary"
GROUP_DESCRIPTION = "Mercenari"
P = f"commands.{GROUP}"


@command("hire", aliases=("assoldo",), min_position=Position.STANDING)
def hire(character: Creature, *words: str) -> None:
    """All'agenzia dei mercenari ingaggia un mercenario: paghi subito la prima ora piu' la tassa di assoldo, poi ogni ora-mud.
    usage: hire <mercenario>
    """
    if not words:
        character.message(character.t(f"{P}.hire.usage"))
        return
    outcome = service.hire(character, words[0])
    mob = next((m for m in service.hired_by(character) if any(k.startswith(words[0].lower()) for k in m.keywords.lower().split())), None)
    cost = service.hire_cost(mob) if mob is not None and outcome == "hired" else 0
    character.message(character.t(f"{P}.hire.{outcome}", name=mob.short_description if mob else words[0], cost=cost, max=service.MAX_ONLINE))


@command("mercenaries", aliases=("mercenari",), min_position=Position.RESTING)
def mercenaries(character: Creature) -> None:
    """Mostra i mercenari che hai assoldato (costo e ore di servizio rimaste) e, all'agenzia, quelli disponibili.
    usage: mercenaries
    """
    lines = service.own_lines(character)
    if service.agent_in_room(character) is not None:
        lines += service.list_lines(character)
    character.tell(*lines)


@command("dismiss", aliases=("congedo",), min_position=Position.RESTING)
def dismiss(character: Creature, *words: str) -> None:
    """Licenzia un mercenario che ti segue.
    usage: dismiss <mercenario>
    """
    mob = next((m for m in service.hired_by(character) if words and any(k.startswith(words[0].lower()) for k in m.keywords.lower().split())), None)
    if mob is None:
        character.message(character.t(f"{P}.dismiss.no_such"))
        return
    service.dismiss(mob)
    character.message(character.t(f"{P}.dismiss.done", name=mob.short_description))
